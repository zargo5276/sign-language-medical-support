from flask import Flask, render_template, request, redirect, url_for, jsonify
import os
import mysql.connector

app = Flask(__name__)

def get_connection():
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "signdb"),
        charset='utf8'
    )

@app.route('/')
def admin_home():
    depts = request.args.getlist('dept')  # 여러 진료과 리스트

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # 전체 대기 리스트
    cursor.execute("""
        SELECT patient.id, person_info.name, department.name AS department, patient.receipt_number
        FROM patient
        JOIN person_info ON patient.person_id = person_info.id
        JOIN department ON patient.department_id = department.id
        WHERE patient.is_waiting = 1
        ORDER BY patient.receipt_number ASC
    """)
    all_patients = cursor.fetchall()

    # 우측 필터링
    if depts:
        format_strings = ','.join(['%s'] * len(depts))
        cursor.execute(f"""
            SELECT patient.id, person_info.name, department.name AS department,
                   person_info.birth, person_info.age, patient.person_id, patient.receipt_number
            FROM patient
            JOIN person_info ON patient.person_id = person_info.id
            JOIN department ON patient.department_id = department.id
            WHERE patient.is_waiting = 1 AND department.name IN ({format_strings})
            ORDER BY patient.receipt_number ASC
        """, depts)
    else:
        cursor.execute("""
            SELECT patient.id, person_info.name, department.name AS department,
                   person_info.birth, person_info.age, patient.person_id, patient.receipt_number
            FROM patient
            JOIN person_info ON patient.person_id = person_info.id
            JOIN department ON patient.department_id = department.id
            WHERE patient.is_waiting = 1
            ORDER BY patient.receipt_number ASC
        """)
    patients = cursor.fetchall()

    cursor.execute("SELECT COUNT(*) AS total FROM patient WHERE is_waiting = 1")
    total_count = cursor.fetchone()['total']

    cursor.close()
    conn.close()

    return render_template("index.html",
                           all_patients=all_patients,
                           patients=patients,
                           total_count=total_count,
                           selected_depts=depts)

@app.route('/admin/get_patient/<int:patient_id>')
def get_patient(patient_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT 
            patient.id,
            person_info.name,
            person_info.birth,
            person_info.age,
            department.name AS department
        FROM patient
        JOIN person_info ON patient.person_id = person_info.id
        JOIN department ON patient.department_id = department.id
        WHERE patient.id = %s
    """, (patient_id,))
    
    patient = cursor.fetchone()
    cursor.close()
    conn.close()
    return render_template("partials/edit_form.html", patient=patient)

@app.route('/admin/update_patient/<int:patient_id>', methods=['POST'])
def update_patient(patient_id):
    name = request.form['name']
    birth = request.form['birth']
    age = request.form['age']
    department_name = request.form['department']

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT person_id FROM patient WHERE id = %s", (patient_id,))
    person_id = cursor.fetchone()['person_id']

    cursor.execute("SELECT id FROM department WHERE name = %s", (department_name,))
    department_id = cursor.fetchone()['id']

    cursor.execute("""
        UPDATE person_info SET name = %s, birth = %s, age = %s
        WHERE id = %s
    """, (name, birth, age, person_id))

    cursor.execute("""
        UPDATE patient SET department_id = %s WHERE id = %s
    """, (department_id, patient_id))

    conn.commit()
    cursor.close()
    conn.close()

    return jsonify(success=True)

@app.route('/admin/delete_patient/<int:patient_id>', methods=['POST'])
def delete_patient(patient_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM patient WHERE id = %s", (patient_id,))
    conn.commit()
    cursor.close()
    conn.close()
    return redirect(url_for('admin_home'))

@app.route('/admin/get_history/<int:person_id>')
def get_history(person_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT department.name AS department, patient.registered_at
        FROM patient
        JOIN department ON patient.department_id = department.id
        WHERE patient.person_id = %s AND patient.is_waiting = 1
        ORDER BY patient.registered_at DESC
    """, (person_id,))
    current = cursor.fetchall()

    cursor.execute("""
        SELECT department.name AS department, patient.registered_at
        FROM patient
        JOIN department ON patient.department_id = department.id
        WHERE patient.person_id = %s AND patient.is_waiting = 0
        ORDER BY patient.registered_at DESC
    """, (person_id,))
    past = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("partials/history_form.html", current=current, past=past)

@app.route('/admin/enter_patient/<int:patient_id>', methods=['POST'])
def enter_patient(patient_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE patient SET is_waiting = 0 WHERE id = %s", (patient_id,))
    conn.commit()
    cursor.close()
    conn.close()
    return redirect(url_for('admin_home'))

if __name__ == '__main__':
    app.run(debug=True)
