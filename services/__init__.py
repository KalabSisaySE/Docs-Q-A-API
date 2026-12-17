"""Framework-light services shared by the Django apps.

Views and consumers stay thin: they validate input and call into these modules,
which hold the RAG logic (models, vector store, retrieval, citations) and the
cross-cutting helpers (rate limiting, conversation memory, client IPs).
"""
