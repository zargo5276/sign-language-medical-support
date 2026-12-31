import cv2
import os
import re
import json
import numpy as np
from datetime import datetime
from google.cloud import vision
import mysql.connector

# Google Cloud Vision 인증: 서비스 계정 열쇠 파일의 경로를 환경 변수 GOOGLE_APPLICATION_CREDENTIALS에 넣는다

# Vision API 클라이언트
client = vision.ImageAnnotatorClient()

# ✅ DB 연결 함수
def get_connection():
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "signdb"),
        charset='utf8'
    )

# ✅ person_info 테이블에 저장 후 person_id 반환
def insert_person_info(name, birth_str, gender):
    try:
        print(f"📌 insert_person_info 호출됨: name={name}, birth={birth_str}, gender={gender}")

        birth_date = datetime.strptime(birth_str, "%Y-%m-%d")
        today = datetime.today()
        age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))

        conn = get_connection()
        cursor = conn.cursor()

        sql = """
            INSERT INTO person_info (name, birth, age, gender)
            VALUES (%s, %s, %s, %s)
        """
        cursor.execute(sql, (name, birth_str, age, gender))
        person_id = cursor.lastrowid
        print(f"✅ person_info INSERT 완료 → person_id: {person_id}")

        conn.commit()
        cursor.close()
        conn.close()

        return person_id

    except Exception as e:
        print(f"❌ insert_person_info 오류 발생: {e}")
        return None

# ✅ 이름 추출
def extract_name(text):
    match = re.search(r"이름[:\s]*([가-힣]{2,4})", text)
    if match:
        return match.group(1)

    ignore_words = [
        '주민등록', '주민등록증', '자동차운전면허증', '운전면허증',
        '1종보통', '2종보통', '종보통', '자동차', '면허', '증', '도', '청'
    ]
    lines = text.splitlines()
    name_candidates = []

    for line in lines:
        line = line.strip()
        clean_line = re.sub(r"\(.*?\)", "", line)
        clean_line = re.sub(r"[^가-힣]", "", clean_line)

        if 2 <= len(clean_line) <= 4 and not any(word in clean_line for word in ignore_words):
            name_candidates.append(clean_line)

    return name_candidates[0] if name_candidates else "이름 인식 실패"

# ✅ 생년월일과 성별 추출
def extract_birth_gender(text):
    match = re.search(r'(\d{6})[- ]?(\d{7})', text)
    if not match:
        return "생년월일 인식 실패", "성별 인식 실패"

    yymmdd, rest = match.group(1), match.group(2)
    gender_code = rest[0]

    try:
        if gender_code in ["1", "2"]:
            year = 1900 + int(yymmdd[:2])
        elif gender_code in ["3", "4"]:
            year = 2000 + int(yymmdd[:2])
        elif gender_code in ["5", "6"]:
            year = 1900 + int(yymmdd[:2])
        else:
            return "생년월일 변환 오류", "성별 인식 실패"

        month = int(yymmdd[2:4])
        day = int(yymmdd[4:6])
        birth = f"{year:04d}-{month:02d}-{day:02d}"

        gender_map = {
            "1": "남자", "2": "여자",
            "3": "남자", "4": "여자",
            "5": "남자", "6": "여자"
        }
        gender = gender_map.get(gender_code, "성별 인식 실패")

        return birth, gender

    except Exception:
        return "생년월일 변환 오류", "성별 인식 실패"

# ✅ OCR 수행
def ocr_image(image_np):
    _, encoded_image = cv2.imencode('.jpg', image_np)
    content = encoded_image.tobytes()
    image = vision.Image(content=content)
    response = client.text_detection(image=image)

    if response.error.message:
        print("OCR 오류:", response.error.message)
        return ""

    return response.text_annotations[0].description if response.text_annotations else ""

# ✅ OCR 전체 실행 루프 (캡처 이미지 → 분석 → 저장 → 반환)
def run_ocr_loop(image_bytes):
    image_np = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)

    text = ocr_image(image_np)
    name = extract_name(text)
    birth, gender = extract_birth_gender(text)

    if "인식 실패" in name or "인식 실패" in birth or "인식 실패" in gender or "변환 오류" in birth:
        print("❌ OCR 결과에 실패 항목이 포함되어 있어 저장 중단됨.")
        return {
            "status": "fail",
            "name": name,
            "birth": birth,
            "gender": gender
        }

    # ✅ DB 저장 후 person_id 받아오기
    person_id = insert_person_info(name, birth, gender)
    print("✅ DB에 저장된 person_id:", person_id)  # 🟡 디버깅 출력

    result = {
        "name": name,
        "birth": birth,
        "gender": gender,
        "person_id": person_id  # 반드시 포함되어야 함
    }

    with open("ocr_result.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print("📂 ocr_result.json 저장 완료:", result)  # 🟡 디버깅 출력

    return {"status": "success", **result}
