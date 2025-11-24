from flask import Flask, request, jsonify
from flask_cors import CORS
from timetable_logic import generate_class_timetables, generate_teacher_timetables

app = Flask(__name__)
CORS(app)

@app.post("/generate")
def generate():
    data = request.json

    subjects = data["subjects"]  # [{"name":..., "teacher":..., "sessions":...}, ...]
    classes = data["classes"]    # ["1", "2", "3"]

    # Generate class timetables
    class_tables = generate_class_timetables(subjects, classes)

    # Build teacher → subject map
    subj_teacher_map = {s["name"]: s["teacher"] for s in subjects}

    # Generate teacher timetables (requires subj_teacher_map)
    teacher_tables = generate_teacher_timetables(class_tables, subj_teacher_map)

    return jsonify({
        "class_tables": class_tables,
        "teacher_tables": teacher_tables
    })

if __name__ == "__main__":
    app.run(debug=True)

