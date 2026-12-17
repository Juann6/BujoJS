from rest_framework.pagination import PageNumberPagination


class Paginacion(PageNumberPagination):
    """?pagina=2&tamano=50 (máximo 100 por página)."""
    page_query_param = 'pagina'
    page_size_query_param = 'tamano'
    max_page_size = 100
