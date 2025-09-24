# ✅ django_project/Dockerfile
FROM python:3.10

# Create app directory
WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY . .

# Run the development server
CMD ["python", "manage.py", "runserver", "0.0.0.0:8001"]
