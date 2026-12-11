import logging


def get_request_logger(name: str, *, request_id: str) -> logging.LoggerAdapter:
    """
    Adds the handler's request ID to each record from the named logger.
    Called by: views.handler() and its helpers
    """
    return logging.LoggerAdapter(logging.getLogger(name), {'request_id': request_id})
