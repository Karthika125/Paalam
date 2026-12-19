=# PAALAM
### A Bridge from Malayalam-Medium to English-Medium Science

**Team:** Rio Roy, Ashwin Menon, Karthika

**Problem Statement:** 2 – Accessible Learning

## Overview

Paalam is a GenAI-powered bilingual learning companion designed to help Plus One students in Kerala transition from Malayalam-medium to English-medium science education.

Students transitioning to English-medium education often struggle with unfamiliar scientific terminology and complex textbook language. The barrier is not their ability to understand science, but the language in which it is taught.

Paalam bridges this gap by transforming English science textbook content into simple, interactive Malayalam learning experiences while retaining essential English scientific terminology.

Our goal is to gradually develop students' confidence and independence in learning science in English.

## Key Features

### 1. Textbook Page Understanding
- Capture textbook pages using a mobile camera.
- Extract content using Optical Character Recognition (OCR).
- Generate simplified Malayalam explanations.
- Preserve important English scientific terms alongside Malayalam meanings.

### 2. Voice-Based Learning
- Convert explanations into speech.
- Allow students to ask questions through Malayalam voice input.
- Support learners with low vision and reading difficulties.

### 3. Interactive Learning
- Generate simplified summaries.
- Provide step-by-step worked examples.
- Generate simple concept visuals.
- Create practice questions and interactive quizzes.
- Evaluate answers and explain incorrect responses.

### 4. Adaptive Learning
- Assess existing knowledge through short quizzes.
- Adjust explanation complexity based on performance.
- Gradually transition from Malayalam-dominant explanations to English-dominant explanations.
- Encourage independent English-medium learning.

### 5. Offline Learning
- Generate chapter-based learning packs while online.
- Save explanations, summaries, audio and quizzes.
- Access previously generated learning material offline.
- Reduce repeated AI processing and internet dependency.

## Trust and Safety

- **Textbook-grounded responses:** Generate explanations using relevant textbook content.
- **Source references:** Link answers to supporting textbook paragraphs.
- **Uncertainty handling:** Communicate when available textbook content does not support an answer.
- **Teacher verification:** Allow teachers to review and correct generated learning materials.
- **Voice privacy:** Process voice recordings without storing them.
- **Accessibility:** Support low-end smartphones and diverse learning needs.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React, Vite, TypeScript |
| Styling | Tailwind CSS |
| Backend | Python, FastAPI |
| OCR | English and Malayalam OCR |
| AI | Large Language Model |
| Retrieval | Retrieval-Augmented Generation (RAG) |
| Language Processing | AI4Bharat models |
| Speech | Malayalam Speech-to-Text and Text-to-Speech |
| Offline Storage | IndexedDB |
| Database | SQLite / PostgreSQL |
| Architecture | Progressive Web App (PWA) |

## System Architecture

```text
Student
   |
   v
Mobile Web Application
   |
   v
Textbook Page Capture
   |
   v
OCR and Text Extraction
   |
   v
Text Processing and Chunking
   |
   v
Textbook Knowledge Base
   |
   v
Retrieval-Augmented Generation
   |
   v
AI Learning Engine
   |
   +-------------------+
   |         |         |
   v         v         v
Explanation Summary  Quiz
   |
   v
Malayalam Language Processing
   |
   v
Text, Audio and Visuals
   |
   v
Interactive Learning
   |
   v
Offline Learning Pack
