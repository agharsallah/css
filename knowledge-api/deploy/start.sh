#!/bin/sh
# knowledge-api on the VPS (unit knowledge-api.service). The corpus credentials live once on the server, in the
# Ansible-managed /etc/bagcorpus/bagcorpus.env (role bag_corpus): this maps the READ-ONLY login and Qdrant to
# knowledge-api's names, drops every other BAGCORPUS_* variable (the owner login) and starts the server.
# /etc/knowledge-api/knowledge-api.env holds the rest (KNOWLEDGE_API_KEY, model cache, threads).
set -eu
export KNOWLEDGE_DATABASE_URL="${BAGCORPUS_READ_DATABASE_URL:?missing in /etc/bagcorpus/bagcorpus.env}"
export KNOWLEDGE_QDRANT_URL="${BAGCORPUS_QDRANT_URL:?missing in /etc/bagcorpus/bagcorpus.env}"
export KNOWLEDGE_QDRANT_API_KEY="${BAGCORPUS_QDRANT_API_KEY:?missing in /etc/bagcorpus/bagcorpus.env}"
for name in $(env | sed -n 's/^\(BAGCORPUS_[A-Z0-9_]*\)=.*/\1/p'); do unset "$name"; done
: "${KNOWLEDGE_API_KEY:?set KNOWLEDGE_API_KEY in /etc/knowledge-api/knowledge-api.env}"
exec /srv/knowledge-api/venv/bin/knowledge-api serve --host 127.0.0.1 --port 8030
