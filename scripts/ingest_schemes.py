from app.rag import rag_engine


if __name__ == "__main__":
    count = rag_engine.ingest()
    print(f"Loaded scheme documents: {count}")
