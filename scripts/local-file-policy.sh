#!/bin/sh
# Mirrors the public paths in the files distribution. No ListBucket grants.
set -eu
MC=/opt/bitnami/minio-client/bin/mc
# The MinIO image restarts its listener after creating the default buckets.
# Retry each idempotent operation and prevent API startup on persistent errors.
run_mc() {
    remaining=20
    until "$MC" "$@"; do
        remaining=$((remaining - 1))
        [ "$remaining" -gt 0 ] || return 1
        sleep 1
    done
}
run_mc alias set local http://minio:9000 minioadmin minioadmin
for bucket in uploads generated activities scans templates; do
    run_mc mb --ignore-existing "local/lulia-$bucket"
    run_mc anonymous set none "local/lulia-$bucket"
done
cat >/tmp/generated-policy.json <<'JSON'
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"AWS":["*"]},"Action":["s3:GetObject"],"Resource":["arn:aws:s3:::lulia-generated/decks/*","arn:aws:s3:::lulia-generated/hotspots/*","arn:aws:s3:::lulia-generated/library/pd/*","arn:aws:s3:::lulia-generated/worksheets/*"]}]}
JSON
run_mc anonymous set-json /tmp/generated-policy.json local/lulia-generated
cat >/tmp/activities-policy.json <<'JSON'
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"AWS":["*"]},"Action":["s3:GetObject"],"Resource":["arn:aws:s3:::lulia-activities/activities/*"]}]}
JSON
run_mc anonymous set-json /tmp/activities-policy.json local/lulia-activities
