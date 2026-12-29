"""统一的业务错误：响应体固定为 {"error": "<code>", "message": "<说明>"}。"""


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message