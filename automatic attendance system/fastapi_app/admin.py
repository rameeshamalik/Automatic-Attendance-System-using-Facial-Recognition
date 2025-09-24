# attendance_app/admin.py

from django.contrib import admin
from .models import Student, Subject, Attendance, StudentRepeatSubjects

@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('name', 'roll_number', 'semester', 'photo_path')
    search_fields = ('name', 'roll_number')
    list_filter = ('semester',)

@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'semester')
    list_filter = ('semester',)

@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ('student', 'subject', 'timestamp')
    list_filter = ('subject', 'timestamp')
    search_fields = ('student__name', 'student__roll_number')

admin.site.register(StudentRepeatSubjects)