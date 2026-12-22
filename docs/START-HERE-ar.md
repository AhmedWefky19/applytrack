# ابدأ من هنا

كل سطر أمر واحد. انسخه والصقه في PowerShell واضغط Enter.

1. نزّل ملف الـzip وفك الضغط على الديسكتوب.
2. افتح الفولدر، كليك يمين على مساحة فاضية، واختار "Open in Terminal" أو "Open PowerShell window here".
3. اتأكد إن بايثون متسطب:

```
python --version
```

4. لازم يطلع 3.10 أو أحدث. لو مش موجود نزّله من python.org وعلّم على "Add python.exe to PATH".
5. اعمل بيئة افتراضية:

```
python -m venv .venv
```

6. فعّلها:

```
.venv\Scripts\Activate.ps1
```

7. لو ظهر خطأ أحمر عن scripts، نفّذ السطر ده مرة واحدة وبعدين كرر السطر اللي فات:

```
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

8. نزّل المكتبات:

```
python -m pip install -r requirements.txt
```

9. اعمل قاعدة البيانات:

```
python -m applytrack init-db
```

10. شغّل الموقع:

```
python -m applytrack serve
```

11. افتح المتصفح على العنوان ده:

```
http://127.0.0.1:5000
```

12. دوس "Try the demo" تشوف الموقع مليان بيانات، أو "Create account" تبدأ من الأول.
13. عشان توقف السيرفر: اضغط Ctrl + C في الـTerminal.

## التجربة والاختبارات

14. نزّل أدوات الاختبار:

```
python -m pip install -r requirements-dev.txt
```

15. شغّل الاختبارات:

```
python -m pytest -q
```

16. لازم يطلع في الآخر `160 passed`.

## رفع المشروع على GitHub

17. اعمل ريبو جديد اسمه applytrack على GitHub، من غير README ولا .gitignore.
18. ارجع للفولدر ونفّذ:

```
git init
```

```
git add .
```

```
git commit -m "first commit"
```

```
git branch -M main
```

```
git remote add origin https://github.com/AhmedWefky19/applytrack.git
```

```
git push -u origin main
```

## النشر على Render

19. ادخل render.com واعمل New ثم Blueprint واختار الريبو، وبعدين Apply.
20. أول مرة بس: من Settings في الـservice ضيف Environment Variable اسمها `APPLYTRACK_SECRET` وقيمتها أي نص طويل عشوائي.
21. لما يخلص الـdeploy هتلاقي لينك زي `https://applytrack-xxxx.onrender.com`، ده اللينك اللي تحطه في الـCV.

## لو حصلت مشكلة

- `python` مش معروف: جرّب `py` بدلها، أو نزّل بايثون تاني وعلّم على Add to PATH.
- `No module named applytrack`: اتأكد إنك واقف في فولدر المشروع اللي فيه `wsgi.py`.
- البورت 5000 مشغول: نفّذ `python -m applytrack serve --port 5001` وافتح `http://127.0.0.1:5001`.
