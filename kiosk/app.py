from flask import Flask, render_template, request, jsonify
from datetime import datetime
import json
import base64
import numpy as np
import os
import mysql.connector
from ocr_engine import run_ocr_loop  # OCR 처리 함수

app = Flask(__name__)
current_number = 0

# ✅ DB 연결 함수
def get_connection():
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "signdb"),
        charset='utf8'
    )

# ✅ 생년월일로 age 계산 함수
def calculate_age(birth):
    birth_date = datetime.strptime(birth, "%Y-%m-%d").date()
    today = datetime.today().date()
    return today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))

# ✅ 기존 환자 조회 함수
def find_existing_person(name, birth, gender):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True, buffered=True)
    sql = "SELECT id FROM person_info WHERE name=%s AND birth=%s AND gender=%s"
    cursor.execute(sql, (name, birth, gender))
    result = cursor.fetchone()
    cursor.close()
    conn.close()
    return result["id"] if result else None

# ✅ 새 환자 등록 함수 (age 포함)
def insert_new_person(name, birth, gender):
    age = calculate_age(birth)
    conn = get_connection()
    cursor = conn.cursor()
    try:
        sql = "INSERT INTO person_info (name, birth, gender, age) VALUES (%s, %s, %s, %s)"
        cursor.execute(sql, (name, birth, gender, age))
        conn.commit()
        person_id = cursor.lastrowid
    except mysql.connector.IntegrityError:
        conn.rollback()
        person_id = find_existing_person(name, birth, gender)
    finally:
        cursor.close()
        conn.close()
    return person_id

def get_next_receipt_number():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT MAX(receipt_number) FROM patient")
    result = cursor.fetchone()
    cursor.close()
    conn.close()
    return (result[0] or 0) + 1



# ✅ 진료 접수 기록 저장
def insert_patient_record(person_id, dept_id):
    receipt_number = get_next_receipt_number()
    conn = get_connection()
    cursor = conn.cursor()
    sql = """
        INSERT INTO patient (person_id, department_id, receipt_number, is_waiting, registered_at)
        VALUES (%s, %s, %s, %s, NOW())
    """
    cursor.execute(sql, (person_id, dept_id, receipt_number, True))
    conn.commit()
    cursor.close()
    conn.close()
    return receipt_number  # 키오스크에서 보여주기 위해 반환


# ✅ OCR 처리 라우트
@app.route('/ocr_process', methods=['POST'])
def process_ocr_image():
    data = request.get_json()
    image_data = data['image'].split(',')[1]
    image_bytes = base64.b64decode(image_data)

    result = run_ocr_loop(image_bytes)

    if result["status"] == "fail":
        return jsonify({"success": False})

    return jsonify({"success": True, "result": result})

# ✅ verify: 환자 확인 및 등록
@app.route('/verify', methods=['POST'])
def verify():
    data = request.get_json()
    name = data['name']
    birth = data['birth']
    gender = data['gender']

    # 1. 기존 환자 검색
    person_id = find_existing_person(name, birth, gender)

    # 2. 없으면 신규 등록
    if not person_id:
        person_id = insert_new_person(name, birth, gender)

    # 3. 대기 중인 환자인지 확인
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT id FROM patient
        WHERE person_id = %s AND is_waiting = 1
    """, (person_id,))
    existing_waiting = cursor.fetchone()
    cursor.close()
    conn.close()

    # 4. OCR 결과 저장
    data['person_id'] = person_id
    with open("ocr_result.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

    # ✅ 5. 템플릿에 대기 상태 전달
    return render_template("verify.html",
                           name=name,
                           birth=birth,
                           gender=gender,
                           already_waiting=bool(existing_waiting))


# ✅ 진료과 선택 시 접수 등록
@app.route('/department/<dept_name>')
def department_page(dept_name):
    dept_map = {
        '내과': 1, '정형외과': 2, '이비인후과': 3, '안과': 4,
        '피부과': 5, '산부인과': 6, '정신의학과': 7, '비뇨기과': 8
    }
    qr_map = {key: 'pptqrcode.png' for key in dept_map}

    dept_id = dept_map.get(dept_name, 0)
    qr_image = qr_map.get(dept_name, 'pptqrcode.png')

    try:
        with open("ocr_result.json", "r", encoding="utf-8") as f:
            result = json.load(f)
        person_id = result["person_id"]
        if not person_id:
            raise ValueError("person_id 없음")
    except Exception as e:
        return f"❌ 오류: person_id를 불러올 수 없습니다. 다시 OCR을 수행해주세요.<br><br>상세: {e}", 400

    # ✅ 대기번호 부여 및 저장
    receipt_number = insert_patient_record(person_id, dept_id)

    return render_template("finish.html", dept=dept_name, qr_image=qr_image, wait_number=receipt_number)

@app.route('/reset_ocr')
def reset_ocr():
    try:
        os.remove("ocr_result.json")
    except FileNotFoundError:
        pass
    return render_template("ocr.html")


# ✅ 기본 페이지들
@app.route('/')
def index():
    return render_template("index.html")

@app.route('/ocr')
def ocr():
    return render_template("ocr.html")

@app.route('/check')
def check():
    return render_template("check.html")

@app.route('/select')
def select():
    departments = [
        {"name": "내과", "image": "내과.png"},
        {"name": "정형외과", "image": "정형외과.png"},
        {"name": "이비인후과", "image": "이비인후과.png"},
        {"name": "안과", "image": "안과.png"},
        {"name": "피부과", "image": "피부과.png"},
        {"name": "산부인과", "image": "산부인과.png"},
        {"name": "정신의학과", "image": "정신의학과.png"},
        {"name": "비뇨기과", "image": "비뇨기과.png"}
    ]
    return render_template("select.html", departments=departments)

if __name__ == '__main__':
    app.run(debug=True)
