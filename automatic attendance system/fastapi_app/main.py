from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from datetime import datetime
import face_recognition # pyright: ignore[reportMissingImports]
import numpy as np
import os
import psycopg2
import pickle
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
import traceback
from io import BytesIO
from fastapi.responses import FileResponse
from pathlib import Path


app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # OR ["http://127.0.0.1:8001"]
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Dynamically find the "static" folder relative to this file
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

# Serve index.html at "/"
@app.get("/")
async def serve_homepage():
    return FileResponse(STATIC_DIR / "index.html")

# Serve markattendance.html at "/markattendance"
@app.get("/markattendance")
async def serve_mark_attendance_page():
    return FileResponse(STATIC_DIR / "markattendance.html")

# Serve register.html at "/register"
@app.get("/register")
async def serve_register_page():
    return FileResponse(STATIC_DIR / "register.html")

# Mount the static folder
app.mount("/static", StaticFiles(directory="static"), name="static")

# Serve index.html at root
@app.get("/", response_class=FileResponse)
async def serve_home():
    return FileResponse("static/index.html")

@app.get("/markattendance")
async def serve_mark_attendance_page():
    # Just serve the page - frontend will handle the mock user
    return FileResponse("static/markattendance.html")

# Add this new endpoint
@app.get("/api/current-user")
async def get_current_user():
    return {
        "id": "demo_user",
        "name": "Demo User"
    }



# Folder to store face encodings
ENCODINGS_DIR = "face_encodings"
os.makedirs(ENCODINGS_DIR, exist_ok=True)

# 📦 Database connection
def get_db():
    return psycopg2.connect(
        dbname="attendance_db",
        user="postgres",
        password="postgres",  # ← Replace with your real password or use env vars
        host="db",
        port="5432"
    )

# 📘 Fetch all subjects from DB
@app.get("/subjects")
def get_all_subjects():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT name, semester FROM attendance_app_subject")
    rows = cur.fetchall()
    cur.close()
    conn.close()

    subjects_by_semester = {}
    for name, semester in rows:
        semester_str = str(semester)  # keys should be strings to match JS usage
        if semester_str not in subjects_by_semester:
            subjects_by_semester[semester_str] = []
        subjects_by_semester[semester_str].append(name)

    return subjects_by_semester


# 📘 Fetch repeatable subjects (from semesters below given one)
def get_repeatable_subjects(semester: int):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT name FROM attendance_app_subject WHERE semester < %s", (semester,))
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [row[0] for row in rows]

# ✅ Register a new student
@app.post("/register/")
async def register_student(
    roll_number: str = Form(...),
    name: str = Form(...),
    semester: int = Form(...),
    repeat_subjects: str = Form(...),
    image: UploadFile = File(...)
):
    try:
        # Extract year from roll number (first part before '-')
        session_year = int(roll_number.split("-")[0])
        current_year = datetime.now().year
        
        # Validate year range (current year and up to 4 years back)
        if not (current_year - 4 <= session_year <= current_year):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid session year. Must be between {current_year - 4} and {current_year}."
            )
            
    except (IndexError, ValueError):
        raise HTTPException(
            status_code=400,
            detail="Roll number format must be YYYY-DEPT-ID (e.g., 2023-CS-101)"
        )
    # ===== END OF NEW VALIDATION =====
    
    try:
        
        if semester < 1 or semester > 8:
            raise HTTPException(status_code=400, detail="Semester must be between 1 and 8.")

        # 🎯 Validate repeat subjects
        repeat_list = [sub.strip() for sub in repeat_subjects.split(",") if sub.strip()]
        allowed_repeats = get_repeatable_subjects(semester)
        for subject in repeat_list:
            if subject not in allowed_repeats:
                raise HTTPException(status_code=400, detail=f"Invalid repeat subject: {subject}")

        # 🧠 Face encoding
        img_bytes = await image.read()
        img = face_recognition.load_image_file(BytesIO(img_bytes))
        encodings = face_recognition.face_encodings(img)
        if not encodings:
            raise HTTPException(status_code=400, detail="No face found in the image.")
        face_encoding = encodings[0]

        # 💾 Save encoding to file
        encoding_filename = f"{roll_number}.pkl"
        with open(os.path.join(ENCODINGS_DIR, encoding_filename), 'wb') as f:
            pickle.dump(face_encoding, f)

        # 📥 Insert student into DB
        conn = get_db()
        cur = conn.cursor()

        # 1. Insert student (without repeat_subjects)
        cur.execute("""
            INSERT INTO attendance_app_student (name, roll_number, semester, photo_path)
            VALUES (%s, %s, %s, %s)
            RETURNING id
        """, (name, roll_number, semester, encoding_filename))
        student_id = cur.fetchone()[0]

        # 2. Link repeat subjects
        for subject_name in repeat_list:
            cur.execute("SELECT id FROM attendance_app_subject WHERE name = %s", (subject_name,))
            subject = cur.fetchone()
            if subject:
                subject_id = subject[0]
                cur.execute("""
                    INSERT INTO attendance_app_student_repeat_subjects (student_id, subject_id)
                    VALUES (%s, %s)
                """, (student_id, subject_id))

        conn.commit()
        cur.close()
        conn.close()

        return JSONResponse({"message": "Student registered successfully"})

    except Exception as e:
        traceback.print_exc()
        return JSONResponse({"error": str(e)}, status_code=500)

# ✅ Mark attendance
@app.post("/mark-attendance/")
async def mark_attendance(
    subject: str = Form(...),
    image: UploadFile = File(...)
):
    try:
        # ✅ Validate subject
        subjects_dict = get_all_subjects()
        all_subjects = [sub for subject_list in subjects_dict.values() for sub in subject_list]
        if subject not in all_subjects:
            raise HTTPException(status_code=400, detail="Invalid subject.")

        # 🧠 Face encoding from uploaded image
        img_bytes = await image.read()
        img = face_recognition.load_image_file(BytesIO(img_bytes))
        test_encodings = face_recognition.face_encodings(img, model='large')

        if not test_encodings:
            raise HTTPException(status_code=400, detail="No face found in the image.")

        test_encoding = test_encodings[0]

        # 🔁 Compare with all registered faces
        for filename in os.listdir(ENCODINGS_DIR):
            if not filename.endswith('.pkl'):
                continue

            with open(os.path.join(ENCODINGS_DIR, filename), 'rb') as f:
                known_encoding = pickle.load(f)

            match = face_recognition.compare_faces([known_encoding], test_encoding, tolerance=0.5)[0]
            if not match:
                continue

            roll_number = filename.replace(".pkl", "")

            conn = get_db()
            cur = conn.cursor()

            # 🎓 Get student info
            cur.execute("""
                SELECT id, name, semester FROM attendance_app_student
                WHERE roll_number = %s
            """, (roll_number,))
            student_row = cur.fetchone()

            if not student_row:
                cur.close()
                conn.close()
                continue

            student_id, student_name, student_semester = student_row

            # 📚 Get subject info
            cur.execute("""
                SELECT id, semester FROM attendance_app_subject
                WHERE name = %s
            """, (subject,))
            subject_row = cur.fetchone()

            if not subject_row:
                cur.close()
                conn.close()
                raise HTTPException(status_code=400, detail="Subject not found.")

            subject_id, subject_semester = subject_row

            # ✅ Check eligibility (semester or repeat)
            is_allowed = subject_semester == student_semester
            if not is_allowed:
                cur.execute("""
                    SELECT COUNT(*) FROM attendance_app_student_repeat_subjects srs
                    WHERE srs.student_id = %s AND srs.subject_id = %s
                """, (student_id, subject_id))
                is_allowed = cur.fetchone()[0] > 0

            if not is_allowed:
                cur.close()
                conn.close()
                raise HTTPException(status_code=403, detail="You are not registered for this subject.")

            # ✅ Prevent duplicate attendance in same day
            today = datetime.now().date()
            cur.execute("""
                SELECT COUNT(*) FROM attendance_app_attendance
                WHERE student_id = %s AND subject_id = %s AND DATE(timestamp) = %s
            """, (student_id, subject_id, today))
            already_marked = cur.fetchone()[0] > 0

            if already_marked:
                cur.close()
                conn.close()
                raise HTTPException(
                    status_code=409,
                    detail=f"You have already marked attendance for {subject} today."
                )

            # ✅ Save attendance
            cur.execute("""
                INSERT INTO attendance_app_attendance (student_id, subject_id, timestamp)
                VALUES (%s, %s, %s)
            """, (student_id, subject_id, datetime.now()))

            conn.commit()
            cur.close()
            conn.close()

            return JSONResponse({
                "success": True,
                "message": "Attendance marked successfully",
                "student_name": student_name,
                "roll_number": roll_number
            })

        # ❌ No match found
        raise HTTPException(status_code=404, detail="Face not recognized. Please register first.")

    except HTTPException as e:
        raise e
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="Server error during attendance. Please try again.")

@app.get("/attendance-records")
def get_attendance_records(subject: str, date: str = None):
    conn = get_db()
    cur = conn.cursor()
    
    try:
        # Get subject ID first
        cur.execute("SELECT id FROM attendance_app_subject WHERE name = %s", (subject,))
        subject_row = cur.fetchone()
        if not subject_row:
            raise HTTPException(status_code=404, detail="Subject not found")
        
        subject_id = subject_row[0]
        
        # Base query
        query = """
            SELECT a.timestamp, s.name as student_name, s.roll_number 
            FROM attendance_app_attendance a
            JOIN attendance_app_student s ON a.student_id = s.id
            WHERE a.subject_id = %s
        """
        params = [subject_id]
        
        # Add date filter if specified (and not "all")
        if date and date.lower() != "all":
            if date.lower() == "today":
                today = datetime.now().date()
                query += " AND DATE(a.timestamp) = %s"
                params.append(today)
            else:
                try:
                    selected_date = datetime.strptime(date, "%Y-%m-%d").date()
                    query += " AND DATE(a.timestamp) = %s"
                    params.append(selected_date)
                except ValueError:
                    raise HTTPException(status_code=400, detail="Invalid date format")
        
        query += " ORDER BY a.timestamp DESC"
        
        cur.execute(query, tuple(params))
        
        records = []
        for timestamp, student_name, roll_number in cur.fetchall():
            records.append({
                "timestamp": timestamp.isoformat(),
                "student_name": student_name,
                "roll_number": roll_number
            })
            
        return records
        
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close()
        conn.close()

@app.get("/attendance-dates")
def get_available_dates(subject: str):
    conn = get_db()
    cur = conn.cursor()
    
    try:
        # Get subject ID first
        cur.execute("SELECT id FROM attendance_app_subject WHERE name = %s", (subject,))
        subject_row = cur.fetchone()
        if not subject_row:
            raise HTTPException(status_code=404, detail="Subject not found")
        
        subject_id = subject_row[0]
        
        # Get distinct dates with records for this subject
        cur.execute("""
            SELECT DISTINCT DATE(timestamp) as record_date
            FROM attendance_app_attendance
            WHERE subject_id = %s
            ORDER BY record_date DESC
        """, (subject_id,))
        
        dates = [{"value": "today", "display": "Today"}]
        dates.extend({
            "value": row[0].strftime("%Y-%m-%d"),
            "display": row[0].strftime("%b %d, %Y")
        } for row in cur.fetchall())
        
        dates.append({"value": "all", "display": "All Dates"})
        
        return dates
        
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close()
        conn.close()
        
@app.post("/check-face-detection")
async def check_face_detection(image: UploadFile = File(...)):
    try:
        img_bytes = await image.read()
        img = face_recognition.load_image_file(BytesIO(img_bytes))
        face_locations = face_recognition.face_locations(img)
        
        return {
            "face_detected": len(face_locations) > 0,
            "face_count": len(face_locations)
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))