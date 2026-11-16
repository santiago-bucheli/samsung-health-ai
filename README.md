# 🫀 Samsung Health AI: Biometric Copilot & RAG Engine

[![Python 3.10+](https://img.shields.io/badge/python-3.10%25-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-UI-FF4B4B.svg)](https://streamlit.io/)
[![LangGraph](https://img.shields.io/badge/LangGraph-Orchestration-0055FF.svg)](https://github.com/langchain-ai/langgraph)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-336791.svg)](https://github.com/pgvector/pgvector)

A production-grade, local-first biometric copilot and analytics dashboard that merges real-time wearable telemetry (Samsung Health / Galaxy Watch 7) with scientific biohacking protocols using an advanced RAG (Retrieval-Augmented Generation) pipeline, Model Context Protocol (MCP), and LangGraph.

---

## 🌟 Key Features

* **Soft-Light Bento UI:** Custom Streamlit dashboard inspired by modern health glassmorphism, featuring real-time CSS GPU-accelerated micro-animations, unified multi-metric KPI cards, and responsive time filters (*Hoy, 7 Días, 1 Mes, 3 Meses, Anual*).
* **Autonomous Biometric Copilot:** Powered by Google Gemini and LangGraph, capable of querying live SQL metrics via MCP tools and reasoning over scientific literature.
* **Semantic Knowledge Retrieval (pgvector):** Automatically chunks and embeds sports science and chronobiology literature (`.md` compendiums) into PostgreSQL using cosine similarity for evidence-based recommendations.
* **Intelligent Nutrition & Meal Logger:** Natural language interface that lets you log meals, calculate macronutrient ratios, and update PostgreSQL tables on the fly.
* **Strict Security & Privacy First:** Zero exposure of personal credentials (`.env` configuration) and includes a built-in **Synthetic Data Generator** (`scripts/generate_mock_data.py`) so anyone can clone and test the project instantly.

---

## 🏛️ System Architecture

```text
+-----------------------------------------------------------------+
|                        Streamlit UI (Bento)                     |
+-----------------------------------------------------------------+
          |                                       |
          v                                       v
+-----------------------+               +-------------------------+
| LangGraph Agent Agent | <-----------> | MCP Server (PostgreSQL) |
+-----------------------+               +-------------------------+
          |                                       |
          v                                       v
+-----------------------+               +-------------------------+
| Gemini 2.5/1.5 API    |               | pgvector (Semantic RAG) |
+-----------------------+               +-------------------------+