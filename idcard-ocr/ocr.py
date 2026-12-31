import cv2
import easyocr
import numpy as np
import re

def load_roi_config(filepath="roi_config.txt"):
    with open(filepath, "r") as f:
        line = f.readline()
        roi_top, roi_bottom = map(int, line.strip().split(","))
    return roi_top, roi_bottom

def extract_info(results, roi_top, roi_bottom):
    name = None
    birth = None
    gender = None
    id_box_y = None
    name_candidates = []

    for (bbox, text, conf) in results:
        text_clean = text.replace(" ", "").replace(":", "").replace(".", "")
        text_clean = text_clean.replace("l", "1").replace("I", "1").replace("O", "0").replace("o", "0")

        if not re.fullmatch(r'[가-힣0-9\-]+', text_clean):
            continue

        match = re.match(r'(\d{6})[-]?\d{7}', text_clean)
        if match and birth is None:
            birth_raw = match.group(1)
            gender_code = text_clean[6]
            if gender_code not in '1234':
                continue
            birth_year = '19' if gender_code in '12' else '20'
            birth = f"{birth_year}{birth_raw[:2]}-{birth_raw[2:4]}-{birth_raw[4:]}"
            gender = '남자' if gender_code in '13' else '여자'
            id_box_y = min(p[1] for p in bbox)

    if id_box_y:
        for (bbox, text, conf) in results:
            center_y = sum(p[1] for p in bbox) / 4
            text_stripped = text.strip().replace(" ", "")
            if roi_top < center_y < roi_bottom and center_y < id_box_y:
                if re.fullmatch(r'[가-힣]{2,4}', text_stripped):
                    name_candidates.append((center_y, text_stripped))

        if name_candidates:
            name_candidates.sort(key=lambda x: -x[0])
            name = name_candidates[0][1]

    return name, birth, gender

def run_ocr_with_roi(roi_config_path="roi_config.txt"):
    roi_top, roi_bottom = load_roi_config(roi_config_path)
    reader = easyocr.Reader(['ko', 'en'], gpu=False)
    cap = cv2.VideoCapture(0)

    print("📸 주민등록증을 ROI 안에 보여주세요. 인식되면 자동 종료됩니다.")

    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break

        roi_frame = frame[roi_top:roi_bottom, :]
        results = reader.readtext(roi_frame)
        display_frame = frame.copy()

        mask = display_frame.copy()
        alpha = 0.6
        mask[:roi_top] = (0, 0, 0)
        mask[roi_bottom:] = (0, 0, 0)
        display_frame = cv2.addWeighted(mask, alpha, display_frame, 1 - alpha, 0)

        cv2.rectangle(display_frame, (0, roi_top), (frame.shape[1], roi_bottom), (0, 255, 0), 2)

        for (bbox, text, conf) in results:
            if conf < 0.4:
                continue
            bbox = [(int(x), int(y + roi_top)) for (x, y) in bbox]
            pts = np.array(bbox, dtype=np.int32)
            cv2.polylines(display_frame, [pts], True, (0, 255, 0), 2)
            cv2.putText(display_frame, text, pts[0], cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

        name, birth, gender = extract_info(results, roi_top, roi_bottom)
        if name and birth and gender:
            print(f"\n✅ 인식 성공: {name}, {birth}, {gender}")
            with open("info_result.txt", "w", encoding="utf-8") as f:
                f.write(f"{name}, {birth}, {gender}\n")
            break

        cv2.imshow("📷 주민등록증 OCR (Q로 종료)", display_frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()

run_ocr_with_roi("roi_config.txt")
