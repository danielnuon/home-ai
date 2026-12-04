# The sandbox the local coding agent's commands run in (decision 223). Built offline from
# pre-downloaded wheels: docker build --network none -t aip-coder:py312 .
FROM python:3.12-slim
COPY wheels /tmp/wheels
RUN pip install --no-cache-dir --no-index --find-links /tmp/wheels /tmp/wheels/*.whl \
 && rm -rf /tmp/wheels \
 && groupadd -g 65532 coder && useradd -u 65532 -g 65532 -M -d /tmp coder
ENV PYTHONDONTWRITEBYTECODE=1 PIP_NO_INDEX=1 HOME=/tmp
USER 65532:65532
