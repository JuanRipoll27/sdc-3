"""Safe, provider-independent errors shared by HTTP routes and background jobs."""
import grpc

class InsufficientCredits(RuntimeError):
    pass

def is_credit_error(exc):
    if not isinstance(exc, grpc.RpcError):
        return False
    details = (exc.details() or "").lower()
    return exc.code() == grpc.StatusCode.RESOURCE_EXHAUSTED and any(
        term in details for term in ("balance", "credit", "active grants")
    )

def public_error(exc):
    if isinstance(exc, InsufficientCredits):
        return {"code": "insufficient_credits",
                "message": "Stability AI has insufficient credits. Ask for a top-up or use demo mode.",
                "http_status": 402}
    return {"code": "generation_failed",
            "message": "Image generation failed; check backend or worker logs.",
            "http_status": 502}
