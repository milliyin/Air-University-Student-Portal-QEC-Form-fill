import os

from autofillqecteacher import autofiller3
from autofillqecStudentcourse import autofiller2
from autofillqeconlinelearingfeedback import autofiller1

# Login credentials
Id = os.environ["QEC_REGISTRATION_ID"]
Password = os.environ["QEC_PASSWORD"]
Option = 1 # A = 1, B = 2, C = 3, D = 4
InstructorMessage = "good teacher"
Coursemessage = "good course"
Totalteachers=11
totalcources=11

#made by https://github.com/milliyin

autofiller3(Id,Password,Option,InstructorMessage,Coursemessage,Totalteachers)
autofiller2(Id,Password,Option,InstructorMessage,totalcources)
autofiller1(Id,Password,Option,InstructorMessage,Totalteachers)
