FROM python:3.12-slim 

# RUN export HTTPS_PROXY='http://ai:AiIsGreat1@192.168.88.231:664'
RUN mkdir -p /codebase/resources
RUN mkdir -p /codebase/requirements
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates

COPY resources/installer.sh installer.sh
RUN sh installer.sh && rm installer.sh
ENV PATH="/root/.local/bin/:$PATH"
WORKDIR /codebase
RUN uv venv --python 3.12
ENV PATH="/codebase/.venv/bin:$PATH"
ENV VIRTUAL_ENV="/codebase/.venv"
# uncomment if required proxy
# ENV HTTPS_PROXY='http://10.20.151.194:8080' 
# ENV HTTP_PROXY='http://10.20.151.194:8080'
RUN apt-get install -y \
    make \
    gcc \
    g++ \
    musl \
    python3-dev \
    mupdf \
    mupdf-tools \
    libleptonica-dev  \
    libtesseract-dev \
    libmagickwand-dev \
    libmagick++-dev \
    php-imagick




# RUN source .venv/bin/activate

COPY requirements/requirements.txt /codebase/requirements/requirements.txt
COPY pyproject.toml pyproject.toml
COPY README.md README.md
RUN uv pip install -r requirements/requirements.txt
ADD . .
RUN mkdir -p resources/logs

RUN uv pip install -e .

EXPOSE 9090

CMD ["extractor", "run", "-c" , "./resources/config.yml"]

# docker service create --name extractor_api -p 8000:8000 --replicas 5 hubdocker.bmbzr.ir/superpdf/combined_extractor:1
