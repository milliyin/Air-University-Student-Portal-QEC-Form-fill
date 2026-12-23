import os

from autofillqecteacher import autofiller3
from autofillqecStudentcourse import autofiller2
from autofillqeconlinelearingfeedback import autofiller1

# Login credentials
Id = os.environ["QEC_REGISTRATION_ID"]
Password = os.environ["QEC_PASSWORD"]
Option = 1 # A = 1, B = 2, C = 3, D = 4
TeacherStrengths = "Clear explanations and supportive teaching"
TeacherImprovements = "More practical examples and revision time"
TeacherFutureCourse = "Yes, I would take another course with this instructor"
CourseWorkedBest = "Clear explanations and practical examples"
CourseImprovements = "More practical sessions and revision material"
CourseSameTeacher = "Yes, the teaching style supported my learning"
Totalteachers=11
totalcources=11

#made by https://github.com/milliyin

autofiller3(Id,Password,Option,TeacherStrengths,TeacherImprovements,TeacherFutureCourse,Totalteachers)
autofiller2(Id,Password,Option,CourseWorkedBest,CourseImprovements,CourseSameTeacher,totalcources)
autofiller1(Id,Password,Option,TeacherStrengths,Totalteachers)
