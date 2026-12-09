"""The HTTP machinery every route module consumes: the context, the route declaration, the
perimeter and its rate limit and body ceiling, the step-up gate. It imports no domain package of
`api/`, only the request models, so every domain can import it
(`tests/repo/test_layers.py::test_the_api_core_imports_no_domain`).
"""
