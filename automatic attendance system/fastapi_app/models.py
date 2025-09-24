# Example models.py (Django)
from django.db import models

class Subject(models.Model):
    name = models.CharField(max_length=100)
    semester = models.IntegerField()

    def __str__(self):
        return f"{self.name} (Semester {self.semester})"

class Student(models.Model):
    name = models.CharField(max_length=100)
    roll_number = models.CharField(max_length=20, unique=True)
    semester = models.IntegerField()
    photo_path = models.CharField(max_length=255)
    repeat_subjects = models.ManyToManyField(Subject, through='StudentRepeatSubjects')

    def __str__(self):
        return f"{self.name} ({self.roll_number})"

class StudentRepeatSubjects(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)

class Attendance(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.student.name} - {self.subject.name} at {self.timestamp}"