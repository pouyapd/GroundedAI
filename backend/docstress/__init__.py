"""DocStress: robustness testing for document AI and RAG pipelines.

DocStress renders documents whose facts it controls, applies controlled edits (a changed value,
a fact moved across a page or chunk boundary, ...), asks the system under test about those
facts and checks every answer against the value it put there itself. No language model judges
an answer. When a target exposes its intermediate results, each failure is traced to the first
stage that lost the fact: extraction, retrieval, answer or citation.
"""

__version__ = "0.1.0.dev0"
