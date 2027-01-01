# The sandbox the local coding agent's commands run in (decision 226). Built offline from
# pre-downloaded wheels: docker build --network none -t aip-coder:py312 .
# web/ comes from prepare_web.sh: Node and the front end's packages, for web-check.
# cli-config.json comes from write_cli_config.py; run.py refuses an image whose copy differs.
FROM python:3.12-slim
COPY wheels /tmp/wheels
RUN pip install --no-cache-dir --no-index --find-links /tmp/wheels /tmp/wheels/*.whl \
 && rm -rf /tmp/wheels \
 && groupadd -g 65532 coder && useradd -u 65532 -g 65532 -M -d /tmp coder
COPY web /opt/web
COPY web-check /usr/local/bin/web-check
COPY cli-config.json /etc/aiplatform/cli-config.json
# A folder made under a strict umask arrives closed to the sandbox's user, so open what isn't.
RUN chmod 755 /usr/local/bin/web-check \
 && find /opt/web /etc/aiplatform ! -type l \( ! -perm -004 -o -type d ! -perm -005 \) -exec chmod a+rX {} +
ENV PYTHONDONTWRITEBYTECODE=1 PIP_NO_INDEX=1 HOME=/tmp
USER 65532:65532
