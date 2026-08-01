"""프로젝트 루트의 .env를 로드해 OPENAI_API_KEY 등 환경변수를 채운다."""
import os
from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# override=True: 이미 설정된(구식/무효) 시스템 환경변수보다 .env 파일 값을 우선한다.
load_dotenv(os.path.join(ROOT, ".env"), override=True)
