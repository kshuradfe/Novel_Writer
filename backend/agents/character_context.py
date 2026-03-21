from __future__ import annotations

from backend.memory.store import Character


def build_character_context_for_writer(
    characters: list[Character],
    pov_name: str = "",
    visible_names: list[str] | None = None,
) -> str:
    if visible_names is not None:
        visible = set(visible_names)
        target_chars = [char for char in characters if char.name in visible]
    else:
        visible = set()
        target_chars = list(characters)

    if not target_chars:
        return "暂无出场人物信息。"

    blocks: list[str] = []

    for char in target_chars:
        is_pov = (char.name == pov_name) or (not pov_name)
        lines = [f"【{char.name}】{'（本章视角人物）' if is_pov else ''}"]
        lines.append(f"当前状态：{char.current_state}")

        if char.physical_and_buffs:
            lines.append(f"身体与特殊状态：{char.physical_and_buffs}")

        if is_pov:
            if char.inner_voice:
                lines.append(f"内心独白：{char.inner_voice}")
            if char.agenda.deferred:
                lines.append(f"未完成的决定（跨章）：{char.agenda.deferred}")
            if char.agenda.immediate:
                lines.append(f"此刻想做的事：{char.agenda.immediate}")
            if char.agenda.concealed:
                lines.append(f"正在掩盖：{char.agenda.concealed}")

            if char.knowledge.wrong_beliefs:
                lines.append("他/她以为是真的（实际上错了，读者知道）：")
                lines.extend(f"  - {belief}" for belief in char.knowledge.wrong_beliefs)

            if char.knowledge.critical_secrets:
                lines.append("掌握的关键信息：")
                lines.extend(f"  - {secret}" for secret in char.knowledge.critical_secrets)

            if char.relations:
                lines.append(f"{char.name}眼中的各方关系：")
                for rel in char.relations:
                    if visible_names is None or rel.target in visible:
                        lines.append(
                            f"  - 对{rel.target}：表面{rel.surface}，内心{rel.underlying}，信任度：{rel.trust_level}"
                        )
        else:
            for rel in char.relations:
                if rel.target == pov_name:
                    lines.append(f"对{pov_name}表现出：{rel.surface}")
                    break
            if char.agenda.immediate:
                lines.append(
                    f"此刻自己想做的事：{char.agenda.immediate}"
                    "（注：这是 NPC 的内部驱动，不是对 POV 的表面呈现，Writer 应根据这个驱动决定 NPC 在场景里的行为动机，但不要直接泄露给 POV 角色）"
                )

        blocks.append("\n".join(lines))

    return "\n\n".join(blocks)


def build_relationship_snapshot_for_critic(characters: list[Character]) -> str:
    lines: list[str] = []
    for char in characters:
        for rel in char.relations:
            lines.append(
                f"【{char.name} 眼中的 {rel.target}】"
                f"表面[{rel.surface}] | "
                f"内心[{rel.underlying}] | "
                f"信任度[{rel.trust_level}] | "
                f"最近互动：{rel.last_interaction}"
            )
    return "\n".join(lines) if lines else "暂无关系记录。"
