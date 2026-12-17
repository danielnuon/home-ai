# Personas

One file per persona (spec v2 §6, decision 251): front matter plus the prompt. Generated on
2026-12-17 from the roster in spec v1 §14.3, one per role; the grants start as the role's whole
permission profile and can only be narrowed here. `aiplatform.personas` checks every file, and
`tests/aiplatform/test_personas.py` loads them all. `burst` is false for every persona until the
Owner turns external models on.
