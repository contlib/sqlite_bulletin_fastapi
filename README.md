# FastAPI 게시판

의존성을 설치한 뒤 아래 명령으로 실행합니다.

```bash
pip install -r requirements.txt
uvicorn app:app --reload
```

또는 `python app.py`로 실행할 수 있습니다. 서버는 기본적으로 `http://127.0.0.1:8000`에서 시작합니다.

SQLite 데이터베이스 `bulletin.db`와 필요한 테이블은 앱 시작 시 프로젝트 폴더에 자동 생성됩니다. 세션 서명에 사용할 `SECRET_KEY`를 `.env`에 설정하세요. 개발 환경에서만 기본 키가 사용되며, 배포 환경에서는 반드시 충분히 무작위인 키로 교체해야 합니다.
