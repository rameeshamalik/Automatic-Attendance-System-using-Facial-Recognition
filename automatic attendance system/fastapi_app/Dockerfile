# ✅ fastapi_app/Dockerfile

FROM continuumio/miniconda3

WORKDIR /app

# Create a Conda environment with necessary packages
COPY environment.yml .
RUN conda env create -f environment.yml

# Activate the environment
SHELL ["conda", "run", "-n", "faceenv", "/bin/bash", "-c"]

# Copy the app code
COPY . .

# Set environment path
ENV PATH /opt/conda/envs/faceenv/bin:$PATH

# Run the FastAPI app using uvicorn
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
