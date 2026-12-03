# Recipe for the backend container: a small Linux with Python, our libraries and our code.
FROM python:3.13-slim

WORKDIR /app

# Install CPU-only PyTorch first (sentence-transformers needs it). The default version
# includes GPU libraries and is several GB bigger.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

# Copy only the requirements first: Docker caches this step, so changing our code later
# doesn't reinstall every library.
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend ./backend

# The trained models are NOT copied in: docker-compose mounts the models folder at /app/models.
EXPOSE 8000
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
