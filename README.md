# Timetable Generator

## 📁 Project Files

### timetable_logic.py

This Python program automatically generates school/college timetables for multiple classes and teachers using the Harmony Search Algorithm (HSA), a metaheuristic optimization technique. It schedules subjects across a fixed weekly grid (5 days × 5 time slots per day) while minimizing conflicts and constraint violations.

The algorithm tries to satisfy required weekly sessions for each subject, avoids teacher clashes (a teacher cannot teach two classes at the same time), and distributes subjects evenly across the week. It first creates random feasible schedules, then iteratively improves them using harmony memory, pitch adjustment, and repair strategies.

Finally, it outputs class-wise timetables and teacher-wise timetables in a structured JSON-like format, making it suitable for integration into a Flask web application or standalone CLI use.

### backend.py

This code creates a Flask backend API that generates timetables on request. 

When a request is received, it calls the timetable generation logic to create class-wise timetables, then converts those into teacher-wise timetables so each teacher’s schedule is also available. Finally, it returns both timetables as JSON, making it easy to connect with a frontend (like React/HTML) for displaying schedules.

### index.html

A simple web-based UI that collects timetable inputs, sends them to a Flask backend, and displays generated class and teacher schedules dynamically.
