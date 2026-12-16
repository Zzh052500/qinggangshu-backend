"""「问题受理与安全运行」冒烟测试：工单受理 → 查询/筛选 → 转交 → 处理 → 关闭 → 安全事件上报。

用法（先起服务）：
    uv run python scripts/smoke_ticket_flow.py --base-url http://127.0.0.1:8000
"""
import argparse
import sys
import time
import uuid

import requests


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = ap.parse_args()
    base = args.base_url.rstrip("/")
    session_id = f"smoke-{uuid.uuid4().hex[:8]}"
    failures = []

    def check(name, cond, detail=""):
        print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
        if not cond:
            failures.append(name)

    # 0. 等服务就绪（最多 15 秒）
    deadline = time.time() + 15
    while True:
        try:
            requests.get(f"{base}/health", timeout=2)
            break
        except requests.RequestException:
            if time.time() > deadline:
                print(f"服务未就绪：{base}")
                return 1
            time.sleep(0.3)

    # 1. 健康检查
    r = requests.get(f"{base}/health", timeout=5)
    check("GET /health", r.status_code == 200 and r.json().get("ok") is True, r.text[:120])

    # 2. 游客语音报修 → Agent 调 POST /api/tickets（设备故障）
    r = requests.post(
        f"{base}/api/tickets",
        json={
            "session_id": session_id,
            "category": "device",
            "sub_category": "touch_screen",
            "source": "agent",
            "severity": "high",
            "summary": "游客反馈触摸屏点击无反应",
            "detail": "游客称点击屏幕查询路线无响应，已引导至游客中心",
            "poi_id": "P_HUAZANG",
        },
        timeout=5,
    )
    check("POST /api/tickets 201", r.status_code == 201, f"status={r.status_code} {r.text[:120]}")
    if r.status_code != 201:
        print("冒烟失败，后续步骤跳过")
        return 1
    t = r.json()
    ticket_id, ticket_no = t["ticket_id"], t["ticket_no"]
    check("工单初始状态 open", t["status"] == "open", f"no={ticket_no} id={ticket_id}")
    check(
        "webhook_status ∈ pending/sent/skipped/failed",
        t["webhook_status"] in ("pending", "sent", "skipped", "failed"),
        t["webhook_status"],
    )
    check("resolution 默认空串", t.get("resolution") == "", repr(t.get("resolution")))

    # 3. 按 ticket_no / session_id / status 筛选能查到
    r = requests.get(f"{base}/api/tickets", params={"ticket_no": ticket_no}, timeout=5)
    body = r.json() if r.status_code == 200 else {}
    check(
        "GET /api/tickets?ticket_no= 查到工单",
        r.status_code == 200 and body.get("total") == 1 and body["items"][0]["ticket_id"] == ticket_id,
        f"total={body.get('total')}",
    )
    r = requests.get(
        f"{base}/api/tickets", params={"session_id": session_id, "category": "device", "status": "open"}, timeout=5
    )
    check(
        "GET /api/tickets 组合筛选",
        r.status_code == 200 and any(i["ticket_id"] == ticket_id for i in r.json().get("items", [])),
    )

    # 4. 工作人员转交 + 处理中
    r = requests.patch(
        f"{base}/api/admin/tickets/{ticket_id}",
        json={"assignee": "li", "status": "in_progress"},
        timeout=5,
    )
    t2 = r.json() if r.status_code == 200 else {}
    check(
        "PATCH 转交/处理中",
        r.status_code == 200 and t2.get("assignee") == "li" and t2.get("status") == "in_progress",
        f"status={r.status_code}",
    )
    check("未关闭时 closed_at 仍为空", t2.get("closed_at") is None)

    # 5. 处理完成 → 关闭并保存服务结果
    r = requests.patch(
        f"{base}/api/admin/tickets/{ticket_id}",
        json={"status": "closed", "resolution": "已重启触摸屏服务并复测正常"},
        timeout=5,
    )
    t3 = r.json() if r.status_code == 200 else {}
    check(
        "PATCH 关闭并填写处理结果",
        r.status_code == 200
        and t3.get("status") == "closed"
        and t3.get("resolution") == "已重启触摸屏服务并复测正常"
        and t3.get("closed_at") is not None,
        f"closed_at={t3.get('closed_at')}",
    )
    r = requests.patch(f"{base}/api/admin/tickets/{ticket_id}", json={"status": "in_progress"}, timeout=5)
    check("重新打开会清空 closed_at", r.status_code == 200 and r.json().get("closed_at") is None)
    r = requests.patch(f"{base}/api/admin/tickets/{ticket_id}", json={"status": "closed"}, timeout=5)
    check("再次关闭成功", r.status_code == 200 and r.json().get("status") == "closed")

    # 6. 异常分支
    r = requests.patch(f"{base}/api/admin/tickets/{ticket_id}", json={}, timeout=5)
    check("空 PATCH → 422", r.status_code == 422, r.text[:80])
    r = requests.patch(f"{base}/api/admin/tickets/{ticket_id}", json={"assignee": None}, timeout=5)
    check("显式 null → 422", r.status_code == 422, r.text[:80])
    r = requests.post(
        f"{base}/api/tickets",
        json={"category": "device", "summary": "x", "source": "operator"},
        timeout=5,
    )
    check("operator 补录工单 201", r.status_code == 201, f"status={r.status_code}")
    r = requests.patch(f"{base}/api/admin/tickets/t_notexist", json={"status": "closed"}, timeout=5)
    check("不存在工单 PATCH → 404", r.status_code == 404)
    r = requests.get(f"{base}/api/tickets/t_notexist", timeout=5)
    check("不存在工单 GET → 404", r.status_code == 404)

    # 7. 安全运行事件：人工接管 / 急停 / 故障提示
    safety_ok = True
    for intent, takeover in (("takeover", 1), ("estop", 0), ("fault_alert", 0)):
        r = requests.post(
            f"{base}/api/stats",
            json={
                "session_id": session_id,
                "event_type": "safety",
                "modality": "voice",
                "intent": intent,
                "takeover": takeover,
                "poi_id": "P_HUAZANG",
                "response_summary": f"冒烟测试：{intent}",
            },
            timeout=5,
        )
        safety_ok = safety_ok and r.status_code == 201
    check("POST /api/stats event_type=safety ×3", safety_ok)

    # 8. 工单事件流水
    r = requests.post(
        f"{base}/api/stats",
        json={
            "session_id": session_id,
            "event_type": "ticket",
            "modality": "voice",
            "intent": "ticket",
            "ticket_id": ticket_id,
            "response_summary": "已登记工单",
        },
        timeout=5,
    )
    check("POST /api/stats event_type=ticket 201", r.status_code == 201)

    # 9. 等后台 webhook 落定（若配置了飞书），给一秒
    time.sleep(1.0)
    r = requests.get(f"{base}/api/tickets/{ticket_id}", timeout=5)
    check("GET /api/tickets/{id} 最终状态", r.status_code == 200 and r.json()["status"] == "closed",
          f"webhook_status={r.json().get('webhook_status')}")

    print()
    if failures:
        print(f"冒烟失败 {len(failures)} 项: {failures}")
        return 1
    print("冒烟全部通过 ✅")
    return 0


if __name__ == "__main__":
    sys.exit(main())
