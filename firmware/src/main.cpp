#include <Arduino.h>
#include <arm.h>

// ================= CẤU HÌNH CHÂN ESP32 =================
// Khớp 1: Đế (Base - Nema 17)
const int J1_PUL = 16;
const int J1_DIR = 17;

// Khớp 2: Vai (Shoulder - 2x Nema 23 đồng bộ)
const int J2_PUL_1 = 18;
const int J2_DIR_1 = 19;
const int J2_PUL_2 = 22;
const int J2_DIR_2 = 23;
const bool INVERT_SHOULDER_2 = false; // Giữ nguyên false theo đấu dây thực tế của bạn

// Khớp 3: Khuỷu (Elbow - Nema 17 hộp số 5:1)
const int J3_PUL = 25;
const int J3_DIR = 26;

// Servo Gripper & Nút dừng khẩn cấp
const int SERVO_PIN = 21;
const int STOP_BTN_PIN = 33;

// ================= THÔNG SỐ VẬN HÀNH =================
// Tốc độ xung (us) cho từng khớp:
// - jointStartDelayUs: tốc độ khởi động chậm để tránh trượt bước / rung khựng
// - jointMinDelayUs  : tốc độ chạy ổn định tối đa (tăng số nếu muốn chạy chậm hơn nữa)
// - RAMP_STEPS       : số bước tăng tốc và giảm tốc mượt ở 2 đầu
int jointStartDelayUs[3] = {4500, 3000, 2000};
int jointMinDelayUs[3]   = {1800, 1200, 800};
const long RAMP_STEPS = 120;

// Đảo chiều logic DIR cho từng khớp (mặc định true để bù đảo pha của module ULN2803)
// Có thể đổi trực tiếp bằng lệnh 'r' trên Serial Monitor nếu khớp quay ngược chiều mong muốn
bool invertJointDir[3] = {false, false, true};

// Lưu tọa độ hiện tại và trạng thái DIR của 3 khớp (tính từ mốc 0)
long currentPos[3] = {0, 0, 0}; 
bool currentDirState[3] = {false, false, false};
bool referenced[3] = {};
bool servoAttached = false;

// Cấu hình PWM phần cứng (LEDC 50Hz, 14-bit) cho Servo Gripper
const int SERVO_PWM_FREQ = 50;
const int SERVO_PWM_RES  = 14;
const int SERVO_MIN_US   = 544;
const int SERVO_MAX_US   = 2400;

int selectedJoint = 0; // 0: Đế, 1: Vai, 2: Khuỷu

// Bộ đệm nhận lệnh theo dòng (gõ xong bấm Enter mới chạy)
char cmdBuffer[32];
int cmdLen = 0;

// Khai báo trước hàm vì PlatformIO dùng C++ chuẩn (không tự sinh prototype như Arduino IDE)
void printPrompt();
void printMenu();
void processCommand(const char* line);
bool writeGripperAngle(int angle);

void setup() {
  Serial.begin(115200);
  pinMode(STOP_BTN_PIN, INPUT_PULLUP);

  int allPins[] = {J1_PUL, J1_DIR, J2_PUL_1, J2_DIR_1, J2_PUL_2, J2_DIR_2, J3_PUL, J3_DIR};
  for (int p : allPins) {
    pinMode(p, OUTPUT);
    digitalWrite(p, LOW);
  }

  delay(500);
  while (Serial.available() > 0) Serial.read(); // Xóa nhiễu RX lúc mới bật nguồn
  printMenu();
}

bool canStep(int jointIdx, bool dir) {
  if (jointIdx != 0) return true;
  int32_t low, high;
  if (!referenced[0] || !arm_target(arm_defaults[0], arm_defaults[0].min_deg, &low) ||
      !arm_target(arm_defaults[0], arm_defaults[0].max_deg, &high)) return false;
  return dir ? currentPos[0] < high : currentPos[0] > low;
}

// Thiết lập chiều quay cho khớp đang chọn (0, 1, hoặc 2)
// Trả về mức điện áp thực tế xuất ra chân ESP32 (sau khi tính đảo pha ULN2803)
bool setJointDir(int jointIdx, bool dir) {
  currentDirState[jointIdx] = dir;
  bool outLevel = invertJointDir[jointIdx] ? !dir : dir;
  if (jointIdx == 0) {
    digitalWrite(J1_DIR, outLevel ? HIGH : LOW);
  } 
  else if (jointIdx == 1) {
    digitalWrite(J2_DIR_1, outLevel ? HIGH : LOW);
    bool dir2 = INVERT_SHOULDER_2 ? !outLevel : outLevel;
    digitalWrite(J2_DIR_2, dir2 ? HIGH : LOW);
  } 
  else if (jointIdx == 2) {
    digitalWrite(J3_DIR, outLevel ? HIGH : LOW);
  }
  delayMicroseconds(200); // Chờ mức DIR ổn định cho ULN2803 và opto trên driver TB6600
  return outLevel;
}

// Phát 1 xung bước cho khớp đang chọn với độ trễ half-period d (us)
inline void pulseJoint(int jointIdx, int d) {
  if (jointIdx == 0) {
    digitalWrite(J1_PUL, HIGH); delayMicroseconds(d);
    digitalWrite(J1_PUL, LOW);  delayMicroseconds(d);
  } 
  else if (jointIdx == 1) {
    digitalWrite(J2_PUL_1, HIGH); digitalWrite(J2_PUL_2, HIGH);
    delayMicroseconds(d);
    digitalWrite(J2_PUL_1, LOW);  digitalWrite(J2_PUL_2, LOW);
    delayMicroseconds(d);
  } 
  else if (jointIdx == 2) {
    digitalWrite(J3_PUL, HIGH); delayMicroseconds(d);
    digitalWrite(J3_PUL, LOW);  delayMicroseconds(d);
  }
}

// Tính độ trễ mượt (tăng tốc dần từ startDelayUs về minDelayUs trong RAMP_STEPS bước)
int calcRampDelay(int jointIdx, long stepIndex, long rampLen) {
  int startD = jointStartDelayUs[jointIdx];
  int minD   = jointMinDelayUs[jointIdx];
  if (rampLen <= 0 || stepIndex >= rampLen) return minD;
  return startD - (int)(((long)(startD - minD) * stepIndex) / rampLen);
}

// Chế độ 1: Chạy liên tục (có tăng tốc mượt lúc đầu) và đếm bước chính xác tới khi dừng
long runAndCountUntilStop(int jointIdx, bool dir) {
  long countedSteps = 0;
  setJointDir(jointIdx, dir);

  Serial.println("\n>>> DANG CHAY VA DEM BUOC! Nhan phim bat ky (hoac bam nut GPIO 33) de DUNG...");
  delay(50);
  while (Serial.available() > 0) Serial.read();

  while (true) {
    if (!canStep(jointIdx, dir)) {
      Serial.println("[!] J1 chua chot moc hoac da den gioi han 0..90 do.");
      break;
    }
    if (Serial.available() > 0 || digitalRead(STOP_BTN_PIN) == LOW) {
      delay(20);
      while (Serial.available() > 0) Serial.read();
      break;
    }
    int d = calcRampDelay(jointIdx, countedSteps, RAMP_STEPS);
    pulseJoint(jointIdx, d);
    countedSteps++;
    currentPos[jointIdx] += (dir ? 1 : -1);
    if ((countedSteps & 0xFF) == 0) yield();
  }
  return countedSteps;
}

// Chế độ 2: Chạy đúng số bước nhập vào (tăng tốc đầu, giảm tốc cuối mượt mà)
void runExactSteps(int jointIdx, bool dir, long targetSteps) {
  if (targetSteps <= 0) return;
  bool outLevel = setJointDir(jointIdx, dir);

  Serial.printf("\r\n>>> Dang chay Khop %d %s (ESP32 DIR=%s) %ld steps (delay %d->%d us)...\r\n",
                jointIdx + 1,
                dir ? "THUAN" : "NGUOC",
                outLevel ? "HIGH 3.3V / ULN ON" : "LOW 0V / ULN OFF",
                targetSteps,
                jointStartDelayUs[jointIdx],
                jointMinDelayUs[jointIdx]);

  long actualSteps = 0;

  for (long i = 0; i < targetSteps; i++) {
    if (!canStep(jointIdx, dir)) {
      Serial.println("[!] J1 chua chot moc hoac da den gioi han 0..90 do.");
      break;
    }
    if (digitalRead(STOP_BTN_PIN) == LOW) {
      Serial.println("[!] DUNG KHAN CAP BANG NUT NHAN!");
      break;
    }

    long distFromEnd = targetSteps - 1 - i;
    long rampStep = min(i, distFromEnd);
    int d = calcRampDelay(jointIdx, rampStep, RAMP_STEPS);

    pulseJoint(jointIdx, d);
    actualSteps++;
    currentPos[jointIdx] += (dir ? 1 : -1);
    if ((actualSteps & 0xFF) == 0) yield();
  }

  Serial.printf(">> %s: %ld steps | Toa do Khop %d: %ld\r\n",
                actualSteps == targetSteps ? "Hoan thanh" : "Da dung som",
                actualSteps, jointIdx + 1, currentPos[jointIdx]);
}

// Xuất xung PWM 50Hz chuẩn (544-2400 us) ra chân Servo bằng LEDC phần cứng ESP32
bool writeGripperAngle(int angle) {
  if (!servoAttached) {
    servoAttached = ledcAttach(SERVO_PIN, SERVO_PWM_FREQ, SERVO_PWM_RES);
    if (!servoAttached) {
      Serial.println("[!] LEDC attach GPIO 21 that bai: khong co PWM servo!");
      return false;
    }
  }
  angle = constrain(angle, 0, 180);
  int us = map(angle, 0, 180, SERVO_MIN_US, SERVO_MAX_US);
  uint32_t duty = (uint32_t)(((long)us * (1L << SERVO_PWM_RES)) / 20000L);
  if (!ledcWrite(SERVO_PIN, duty)) {
    Serial.println("[!] LEDC write GPIO 21 that bai.");
    return false;
  }
  return true;
}

void printPrompt() {
  Serial.print("Lenh> ");
  Serial.flush();
}

void printForward() {
  double q[3];
  for (int i = 0; i < 3; ++i) {
    if (!referenced[i]) {
      Serial.printf("[!] J%d chua can moc 0.\r\n", i + 1);
      return;
    }
    q[i] = arm_degrees(arm_defaults[i], currentPos[i]);
  }
  ArmPose pose;
  if (!arm_forward(&arm_geometry, q, &pose)) {
    Serial.println("[!] FK: goc ngoai gioi han hoac cau hinh sai.");
    return;
  }
  Serial.printf("[FK CAD] J(deg) %.3f %.3f %.3f | TCP(mm) X=%.2f Y=%.2f Z=%.2f\r\n",
                q[0], q[1], q[2], pose.tcp_mm.x, pose.tcp_mm.y, pose.tcp_mm.z);
}

void printMenu() {
  const char* names[3] = {"Khop 1: DE (Base)", "Khop 2: VAI (2x Nema 23)", "Khop 3: KHUYU (Elbow 5:1)"};
  Serial.println("\r\n================ DIEU KHIEN 3 KHOP & GRIPPER ================");
  for (int i = 0; i < 3; i++) {
    Serial.printf("%s %s  -->  Toa do: %ld steps\r\n", (i == selectedJoint ? "[X]" : "[ ]"), names[i], currentPos[i]);
  }
  Serial.println("-------------------------------------------------------------");
  Serial.println("  1, 2, 3 : Chon khop tuong ung (De / Vai / Khuyu)");
  Serial.println("  a / d   : Chay LIEN TUC Thuan / Nguoc (do gioi han belt)");
  Serial.println("  w<so>   : Chay THUAN dung <so> buoc (VD: w20, w300)");
  Serial.println("  s<so>   : Chay NGUOC dung <so> buoc (VD: s20, s300)");
  Serial.println("  h       : Quay khop dang chon ve lai moc 0 (Home)");
  Serial.println("  0       : Dat vi tri hien tai cua khop lam moc 0");
  Serial.println("  J1: chot moc tai 0 do sau khoi dong; gioi han 0..90 do");
  Serial.println("  fk      : Uoc tinh XYZ tam kep theo bo dem, khong di chuyen");
  Serial.println("  o       : Mo kep (g0); chon g<goc> de kep vat");
  Serial.println("  g<goc>  : Quay Servo Gripper den goc cu the (VD: g45)");
  Serial.println("  gt      : Quet test Servo (30 -> 90 -> 150 -> 90 do)");
  Serial.println("  v<us>   : Doi toc do chay nhanh/cham khop dang chon (VD: v800, v3000)");
  Serial.println("  r       : Dao chieu quay Thuan/Nguoc cua khop dang chon (neu bi nguoc do ULN)");
  Serial.println("  t       : Test dao chan DIR (HIGH/LOW) khong chay buoc de do dien ap");
  Serial.println("=============================================================");
  printPrompt();
}

void processCommand(const char* line) {
  while (*line == ' ' || *line == '\t') line++;
  if (*line == '\0') return;

  char cmd = line[0];
  const char* arg = line + 1;
  while (*arg == ' ' || *arg == '\t') arg++;

  // Chọn khớp 1, 2 hoặc 3
  if (cmd == '?' && *arg == '\0') {
    printMenu();
  }
  else if (strcmp(line, "fk") == 0) {
    printForward();
    printPrompt();
  }
  else if (cmd >= '1' && cmd <= '3' && *arg == '\0') {
    selectedJoint = cmd - '1';
    printMenu();
  }
  // Chạy liên tục đo giới hạn belt
  else if ((cmd == 'a' || cmd == 'A' || cmd == 'd' || cmd == 'D') && *arg == '\0') {
    bool dir = (cmd == 'a' || cmd == 'A');
    long moved = runAndCountUntilStop(selectedJoint, dir);
    Serial.printf("\r\n[!] DA DUNG! Vua chay: %ld steps | Toa do moc 0: %ld steps\r\n", moved, currentPos[selectedJoint]);
    printMenu();
  }
  // Chạy chính xác số bước (w<so> / s<so>)
  else if (cmd == 'w' || cmd == 'W' || cmd == 's' || cmd == 'S') {
    long steps = atol(arg);
    if (steps <= 0) {
      Serial.println("[!] Vui long nhap so buoc > 0 (VD: w20 hoac s20)");
      printPrompt();
      return;
    }
    runExactSteps(selectedJoint, (cmd == 'w' || cmd == 'W'), steps);
    printMenu();
  }
  // Về Home (mốc 0) của khớp đang chọn
  else if ((cmd == 'h' || cmd == 'H') && *arg == '\0') {
    long pos = currentPos[selectedJoint];
    if (pos == 0) {
      Serial.println("\r\n[OK] Khop nay dang o san moc 0!");
    } else {
      runExactSteps(selectedJoint, (pos < 0), abs(pos));
    }
    printMenu();
  }
  // Reset mốc 0
  else if (cmd == '0' && *arg == '\0') {
    currentPos[selectedJoint] = 0;
    referenced[selectedJoint] = true;
    Serial.println("\r\n[OK] Da chot vi tri hien tai lam moc 0!");
    printMenu();
  }
  // Điều khiển Servo Gripper
  else if ((cmd == 'o' || cmd == 'O') && *arg == '\0') {
    if (writeGripperAngle(0)) Serial.println("\r\n[OK] Da gui PWM mo kep (0 do)");
    printPrompt();
  }
  else if ((cmd == 'c' || cmd == 'C') && *arg == '\0') {
    Serial.println("[!] Khong co goc dong co dinh. Nhap g<goc> da kiem tra cho vat.");
    printPrompt();
  }
  else if ((cmd == 'g' || cmd == 'G') && (*arg == 't' || *arg == 'T') && *(arg + 1) == '\0') {
    Serial.println("\r\n>>> Dang quet test Servo (30 -> 90 -> 150 -> 90)...");
    int testAngles[] = {30, 90, 150, 90};
    for (int a : testAngles) {
      if (!writeGripperAngle(a)) break;
      Serial.printf("    Goc: %d do\r\n", a);
      delay(800);
    }
    printPrompt();
  }
  else if (cmd == 'g' || cmd == 'G') {
    if (*arg < '0' || *arg > '9') {
      Serial.println("[!] Vui long nhap goc tu 0 den 180 (VD: g45) hoac 'gt' de test");
      printPrompt();
      return;
    }
    int angle = constrain(atoi(arg), 0, 180);
    if (writeGripperAngle(angle)) Serial.printf("\r\n[OK] Da gui PWM servo: %d do\r\n", angle);
    printPrompt();
  }
  else if (cmd == 'v' || cmd == 'V') {
    int us = atoi(arg);
    if (us < 200 || us > 20000) {
      Serial.println("[!] Nhap delay xung tu 200 den 20000 us (VD: v800 hoac v3000)");
      printPrompt();
      return;
    }
    jointMinDelayUs[selectedJoint] = us;
    if (jointStartDelayUs[selectedJoint] < us) {
      jointStartDelayUs[selectedJoint] = us;
    }
    Serial.printf("\r\n[OK] Khop %d: delay chay = %d us (khoi dong %d us)\r\n",
                  selectedJoint + 1, jointMinDelayUs[selectedJoint], jointStartDelayUs[selectedJoint]);
    printPrompt();
  }
  else if ((cmd == 'r' || cmd == 'R') && *arg == '\0') {
    invertJointDir[selectedJoint] = !invertJointDir[selectedJoint];
    referenced[selectedJoint] = false;
    Serial.printf("\r\n[OK] Khop %d: invertJointDir = %s (da dao chieu w/s)\r\n",
                  selectedJoint + 1, invertJointDir[selectedJoint] ? "true" : "false");
    printPrompt();
  }
  else if ((cmd == 't' || cmd == 'T') && *arg == '\0') {
    const char* dirPins[3] = {"GPIO 17", "GPIO 19 & 23", "GPIO 26"};
    bool nextDir = !currentDirState[selectedJoint];
    bool outLevel = setJointDir(selectedJoint, nextDir);
    Serial.printf("\r\n[TEST DIR] Khop %d (%s) -> ESP32=%s (hay dung dong ho do %s voi GND)\r\n",
                  selectedJoint + 1,
                  dirPins[selectedJoint],
                  outLevel ? "HIGH (~3.3V) / ULN ON" : "LOW (0V) / ULN OFF",
                  dirPins[selectedJoint]);
    printPrompt();
  }
  else {
    Serial.printf("[!] Lenh khong hop le: '%s'\r\n", line);
    printPrompt();
  }
}

void loop() {
  static bool inEscapeSeq = false;
  while (Serial.available() > 0) {
    char c = (char)Serial.read();

    // Bỏ qua chuỗi phím điều hướng ANSI (VD: phím mũi tên) tránh lọt ký tự rác vào bộ đệm
    if (c == 0x1B) {
      inEscapeSeq = true;
      continue;
    }
    if (inEscapeSeq) {
      if ((c >= '@' && c <= '~') || c == '\r' || c == '\n') {
        inEscapeSeq = false;
      }
      continue;
    }

    if (c == '\r' || c == '\n') {
      if (cmdLen > 0) {
        cmdBuffer[cmdLen] = '\0';
        Serial.println();
        processCommand(cmdBuffer);
        cmdLen = 0;
      } else if (c == '\n' || c == '\r') {
        // Nếu bấm Enter trống thì vẫn nhắc dấu nhắc gọn
      }
    }
    else if (c == '\b' || c == 0x7F) {
      if (cmdLen > 0) {
        cmdLen--;
        Serial.print("\b \b"); // Xóa ký tự vừa gõ trên Serial Monitor
      }
    }
    else if (c >= 32 && c <= 126) {
      if (cmdLen < (int)sizeof(cmdBuffer) - 1) {
        cmdBuffer[cmdLen++] = c;
        Serial.print(c); // Echo lại để nhìn thấy chữ đang gõ trên PlatformIO Serial Monitor
      }
    }
  }
}
