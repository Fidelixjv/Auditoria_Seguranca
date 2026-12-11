chave: 20231035000270
Como rodar
1. Backend
cd C:\Users\ryanc\Documents\Auditoria_Seguranca\backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
2. Acessar
- Dashboard: http://127.0.0.1:8000/
- API docs: http://127.0.0.1:8000/docs
3. (Opcional) Frontend dev
cd ..\frontend
npm run dev
→ http://127.0.0.1:5173/
4. Testes
cd ..\backend
.venv\Scripts\python.exe -m pytest tests -q