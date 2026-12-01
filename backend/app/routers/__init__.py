"""业务路由汇总：S11 专用结算路由必须先于通用资源路由注册，

否则 /api/settlement/snapshot 会被 /api/{module}/{entry_id} 抢先匹配。
"""
from app.routers import resource, settlement

ROUTERS = [settlement, resource]
