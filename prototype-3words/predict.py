import cv2
import numpy as np
import torch
import mediapipe as mp
from torch import nn
import os

# ----------------------------
# 전처리 및 스무딩 함수들
# ----------------------------
def normalize_and_pad(kp_seq, sequence_length):
    if kp_seq.shape[0] == 0:
        kp_seq = np.zeros((sequence_length, 42, 2), dtype=np.float32)
    normalized = []
    for frame in kp_seq:
        left_wrist = frame[0]
        right_wrist = frame[21]
        frame_norm = frame.copy()
        frame_norm[:21] -= left_wrist
        frame_norm[21:] -= right_wrist
        normalized.append(frame_norm)
    normalized = np.array(normalized)
    if normalized.shape[0] < sequence_length:
        pad = np.repeat(normalized[-1][np.newaxis, :], sequence_length - normalized.shape[0], axis=0)
        normalized = np.concatenate([normalized, pad], axis=0)
    else:
        idxs = np.linspace(0, normalized.shape[0]-1, sequence_length).astype(int)
        normalized = normalized[idxs]
    return normalized

def filter_static_hand(sequence, movement_threshold=0.01):
    diff = np.diff(sequence, axis=0)
    left_diff = np.linalg.norm(diff[:, 0:21, :], axis=-1)
    right_diff = np.linalg.norm(diff[:, 21:42, :], axis=-1)
    left_mean = np.mean(left_diff)
    right_mean = np.mean(right_diff)
    if left_mean < movement_threshold and right_mean < movement_threshold:
        print(f"Static hand detected. fallback to unfiltered.")
        return None
    if left_mean < right_mean:
        sequence[:, 0:21, :] = 0
    else:
        sequence[:, 21:42, :] = 0
    return sequence

def compute_movement(kp_seq):
    diff = np.diff(kp_seq, axis=0)
    movement = np.linalg.norm(diff, axis=-1)
    return np.mean(movement)

def smooth_keypoints_ema(kp_seq, alpha=0.7):
    T = kp_seq.shape[0]
    smoothed = np.copy(kp_seq)
    for t in range(1, T):
        smoothed[t] = alpha * kp_seq[t] + (1 - alpha) * smoothed[t-1]
    return smoothed

def process_frame(frame, results, last_left, last_right, no_hand_printed):
    frame_keypoints = np.zeros((42, 2), dtype=np.float32)
    if results.multi_hand_landmarks and results.multi_handedness:
        for idx, hand_landmarks in enumerate(results.multi_hand_landmarks):
            handedness = results.multi_handedness[idx].classification[0].label
            landmarks = np.array([[lm.x, lm.y] for lm in hand_landmarks.landmark], dtype=np.float32)
            if handedness == "Left":
                frame_keypoints[0:21] = landmarks
                last_left = landmarks.copy()
            elif handedness == "Right":
                frame_keypoints[21:42] = landmarks
                last_right = landmarks.copy()
        no_hand_printed = False
    else:
        if not no_hand_printed:
            print("No hand detected; using previous landmarks.")
            no_hand_printed = True
        if last_left is not None:
            frame_keypoints[0:21] = last_left
        if last_right is not None:
            frame_keypoints[21:42] = last_right
    return frame_keypoints, last_left, last_right, no_hand_printed

def process_keypoints(kp_seq_buffer, sequence_length, model, device,
                      confidence_threshold=0.8, ambiguous_margin=0.2):
    kp_seq = np.array(kp_seq_buffer)
    kp_seq = normalize_and_pad(kp_seq, sequence_length)
    filtered_seq = filter_static_hand(kp_seq)
    if filtered_seq is None:
        filtered_seq = kp_seq
    smoothed_seq = smooth_keypoints_ema(filtered_seq)
    if compute_movement(smoothed_seq) < 0.005:
        print("Insufficient movement. Skipping.")
        return None, None

    x_tensor = torch.tensor(smoothed_seq, dtype=torch.float32).unsqueeze(0).unsqueeze(2).to(device)
    with torch.no_grad():
        output = model(x_tensor)
        probs = torch.nn.functional.softmax(output, dim=1)
        top_prob, pred = torch.max(probs, dim=1)
        if top_prob.item() < confidence_threshold:
            return None, None
        diff_prob = (torch.topk(probs, 2).values[0][0] - torch.topk(probs, 2).values[0][1]).item()
        if diff_prob < ambiguous_margin:
            return None, None
        return label_map[pred.item()], top_prob.item()

# ----------------------------
# 모델 정의
# ----------------------------
class CNN_LSTMModel(nn.Module):
    def __init__(self, cnn_out_dim, lstm_hidden_size, num_classes, dropout=0.5):
        super().__init__()
        self.cnn = nn.Sequential(
            nn.Conv2d(1, 16, (3,1), padding=(1,0)), nn.BatchNorm2d(16), nn.ReLU(),
            nn.Conv2d(16, 32, (3,1), padding=(1,0)), nn.BatchNorm2d(32), nn.ReLU(),
            nn.Dropout(0.25)
        )
        self.cnn_fc = nn.Sequential(
            nn.Linear(32 * 42 * 2, cnn_out_dim), nn.BatchNorm1d(cnn_out_dim), nn.ReLU()
        )
        self.lstm = nn.LSTM(cnn_out_dim, lstm_hidden_size, 2, batch_first=True, dropout=0.5)
        self.fc = nn.Sequential(
            nn.Linear(lstm_hidden_size, 256), nn.BatchNorm1d(256), nn.ReLU(), nn.Dropout(0.5),
            nn.Linear(256, num_classes)
        )
    def forward(self, x):
        B, T, C, H, W = x.size()
        x = x.view(B * T, C, H, W)
        cnn_out = self.cnn(x).view(B * T, -1)
        cnn_feat = self.cnn_fc(cnn_out).view(B, T, -1)
        lstm_out, _ = self.lstm(cnn_feat)
        return self.fc(lstm_out[:, -1, :])

# ----------------------------
# 실행 준비
# ----------------------------
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
label_map = {0: '감사합니다', 1: '아니', 2: '안녕하세요'}
model = CNN_LSTMModel(256, 128, len(label_map)).to(device)
model.load_state_dict(torch.load("best_model_cnn_lstm.pth", map_location=device))
model.eval()

mp_hands = mp.solutions.hands
hands = mp_hands.Hands(False, max_num_hands=2, min_detection_confidence=0.4, min_tracking_confidence=0.4)
cap = cv2.VideoCapture(0)
sequence_length = 64

keypoints_buffer = []
no_hand_msg_printed = False
no_hand_count = 0
no_hand_threshold = 30
last_left_landmarks, last_right_landmarks = None, None
last_prediction = None

# ----------------------------
# 메인 루프
# ----------------------------
while True:
    ret, frame = cap.read()
    if not ret: break
    frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    results = hands.process(frame_rgb)

    keypoints, last_left_landmarks, last_right_landmarks, no_hand_msg_printed = process_frame(
        frame, results, last_left_landmarks, last_right_landmarks, no_hand_msg_printed
    )

    if results.multi_hand_landmarks:
        for hand_landmarks in results.multi_hand_landmarks:
            for lm in hand_landmarks.landmark:
                h, w, _ = frame.shape
                cx, cy = int(lm.x * w), int(lm.y * h)
                cv2.circle(frame, (cx, cy), 3, (0, 255, 0), -1)

    keypoints_buffer.append(keypoints)
    if not results.multi_hand_landmarks:
        no_hand_count += 1
    else:
        no_hand_count = 0
    if no_hand_count > no_hand_threshold:
        keypoints_buffer.clear()
        no_hand_count = 0

    if len(keypoints_buffer) == sequence_length:
        prediction, conf = process_keypoints(keypoints_buffer, sequence_length, model, device)
        keypoints_buffer.clear()
        if prediction and prediction != last_prediction:
            last_prediction = prediction
            print(f"✅ Prediction: {prediction}")
            cv2.putText(frame, prediction, (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 0), 2)
            output_path = os.path.join(os.path.dirname(__file__), "recognized_words.txt")
            with open(output_path, "a", encoding="utf-8") as f:
                f.write(prediction + "\n")
                print(f"💾 Saved to {output_path}")

    cv2.imshow("Sign Language Recognition", frame)
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()
hands.close()
