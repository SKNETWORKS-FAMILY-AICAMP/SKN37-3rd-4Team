"""MARK 문서의 메타데이터(mark_text, material)를 DB에서 직접 꺼내 확인한다."""

import chromadb

DB_PATH = "data/chroma_db_v2"
COLLECTION_NAME = "waste_rules_v2"
TARGET_IDS = ["MARK_008", "MARK_015", "MARK_025"]


def main():
    client = chromadb.PersistentClient(path=DB_PATH)
    collection = client.get_collection(COLLECTION_NAME)

    result = collection.get(ids=TARGET_IDS, include=["metadatas"])

    for doc_id, meta in zip(result["ids"], result["metadatas"]):
        mark_text = meta.get("mark_text")
        material = meta.get("material")
        title = meta.get("title")
        print(f"{doc_id} | mark_text={mark_text} | material={material} | title={title}")


if __name__ == "__main__":
    main()