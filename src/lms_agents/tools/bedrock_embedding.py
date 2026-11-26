"""
Bedrock Embedding — Amazon Titan Text Embeddings V2 (1024 dimensions).

Uses boto3 with AWS credentials from .env. In dev, connects to Bedrock
remotely. In prod (Fargate), uses IAM role — same code, no config change.
"""
import json
import logging
import os
from typing import Optional
from types import SimpleNamespace

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError, NoCredentialsError
from src.lms_agents.tools.llm_usage import current_context, provider_attempt, record, usage_context

log = logging.getLogger(__name__)

_client: Optional[object] = None


def _get_client():
    """Lazy-init the Bedrock Runtime client.

    Pool size is bumped to 50 so concurrent embedder scripts (e.g.
    scripts/embed_standards_parallel.py with 16+ workers) don't thrash
    connections. Default botocore pool is 10, which caused 'connection pool
    is full, discarding connection' warnings and dropped throughput from
    ~140/sec to ~53/sec during the Phase 2 standards embed pass.
    """
    global _client
    if _client is None:
        config = Config(
            region_name=os.environ.get("AWS_REGION", "us-east-1"),
            max_pool_connections=50,
            retries={"max_attempts": 3, "mode": "standard"},
        )
        _client = boto3.client(
            "bedrock-runtime",
            aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY"),
            config=config,
        )
    return _client


def embed_text(text: str) -> list[float] | None:
    """
    Embed a single text string using Bedrock Titan V2.
    Returns a 1024-dimensional vector, or None on failure.
    """
    if not text or not text.strip():
        return None

    # Titan V2 has a 8192 token limit; truncate long text to ~30k chars
    truncated = text[:30000]

    try:
        client = _get_client()
        model_id = os.environ.get(
            "BEDROCK_EMBEDDING_MODEL", "amazon.titan-embed-text-v2:0"
        )
        with usage_context(agent="retrieval_embedding"), provider_attempt(model_id):
            try:
                response = client.invoke_model(modelId=model_id, body=json.dumps({"inputText": truncated}))
            except NoCredentialsError:
                log.warning("AWS credentials not configured — embedding skipped")
                return None
            result = json.loads(response["body"].read())
        if current_context().get("browser_task_id"):
            count = result.get("inputTextTokenCount")
            usage = SimpleNamespace(input_tokens=count, output_tokens=0) if type(count) is int and count > 0 else None
            metadata = response.get("ResponseMetadata") or {}
            record(SimpleNamespace(usage=usage, id=metadata.get("RequestId")), model_id,
                   agent="retrieval_embedding", usage_reported=usage is not None and
                   os.environ.get("AWS_REGION", "us-east-1") == "us-east-1")
        return result["embedding"]
    except ClientError as e:
        log.warning("Bedrock embedding failed (%s)", (e.response.get("Error") or {}).get("Code", "ClientError"))
        return None
    except Exception as e:
        log.warning("Unexpected embedding error (%s)", type(e).__name__)
        return None


def embed_batch(texts: list[str]) -> list[list[float] | None]:
    """
    Embed a batch of texts. Titan V2 doesn't support native batching,
    so we call embed_text sequentially.

    Returns list of embeddings (or None for failures) in same order as input.
    """
    results = []
    for i, text in enumerate(texts):
        embedding = embed_text(text)
        results.append(embedding)
        if (i + 1) % 50 == 0:
            log.info(f"  Embedded {i + 1}/{len(texts)} chunks")
    return results
