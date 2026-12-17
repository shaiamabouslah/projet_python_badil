import sys

from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct

from badil.embedding.index import CHUNKS_COLLECTION, NAMES_COLLECTION, PARAPHARMACY_COLLECTION, server_url
from badil.paths import QDRANT_PATH

COLLECTIONS = (NAMES_COLLECTION, CHUNKS_COLLECTION, PARAPHARMACY_COLLECTION)
BATCH_SIZE = 256


def copy_collection(local: QdrantClient, server: QdrantClient, name: str) -> int:
    config = local.get_collection(name).config.params.vectors
    if server.collection_exists(name):
        server.delete_collection(name)
    server.create_collection(name, vectors_config=config)
    copied, offset = 0, None
    while True:
        points, offset = local.scroll(name, limit=BATCH_SIZE, offset=offset, with_payload=True, with_vectors=True)
        if points:
            server.upsert(name, [PointStruct(id=p.id, vector=p.vector, payload=p.payload) for p in points])
            copied += len(points)
        if offset is None:
            return copied


def run(url: str) -> None:
    local = QdrantClient(path=str(QDRANT_PATH))
    server = QdrantClient(url=url)
    for name in COLLECTIONS:
        copied = copy_collection(local, server, name)
        print(f"{name}: {copied} points copied, server has {server.count(name).count}", flush=True)
    local.close()


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else server_url() or "http://localhost:6333")
