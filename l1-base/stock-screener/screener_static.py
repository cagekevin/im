"""stock-screener 静态数据发布地址与版本路径。"""

BASE_URL = "https://xang1234.github.io/stock-screener/static-data/"
MANIFEST_URL = BASE_URL + "manifest.json"


def data_url(manifest):
    """按发布清单定位当期数据目录。"""
    root = manifest["data_root"]
    if root and not root.endswith("/"):
        root += "/"
    return BASE_URL + root
