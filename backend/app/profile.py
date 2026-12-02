"""Build the structured professional profile from the master CVs' paragraph maps.

English and Spanish paragraphs are paired by their position in the CV structure, so each
profile item holds the same fact in both languages. The profile is the single source of
truth for later phases; editing it never touches the original files.
"""
from __future__ import annotations

from difflib import SequenceMatcher

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .cv_map import parse_fields
from .masters import active_master
from .models import CVParagraph, MasterCV, ProfileItem, ProfileItemRevision

SKIP_ROLES = {"blank", "section_heading"}


def _content(master: MasterCV | None) -> list[CVParagraph]:
    if master is None:
        return []
    return [p for p in master.paragraphs if p.role not in SKIP_ROLES]


def align(en: list[CVParagraph], es: list[CVParagraph]) -> list[tuple[CVParagraph | None, CVParagraph | None]]:
    """Pair paragraphs whose (section, role) sequence matches; leave the rest unpaired."""
    a = [(p.section, p.role) for p in en]
    b = [(p.section, p.role) for p in es]
    pairs: list[tuple[CVParagraph | None, CVParagraph | None]] = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag == "equal":
            pairs.extend(zip(en[i1:i2], es[j1:j2]))
        elif tag == "replace" and (i2 - i1) == (j2 - j1) and all(
            en[i1 + k].section == es[j1 + k].section for k in range(i2 - i1)
        ):
            # Same section, different label guess on one side: still the same fact.
            pairs.extend(zip(en[i1:i2], es[j1:j2]))
        else:
            pairs.extend((p, None) for p in en[i1:i2])
            pairs.extend((None, p) for p in es[j1:j2])
    return pairs


def build_profile(db: Session, user_id: int) -> list[ProfileItem]:
    en_master = active_master(db, user_id, "en")
    es_master = active_master(db, user_id, "es")
    if not en_master and not es_master:
        return []

    old = db.scalars(select(ProfileItem).where(ProfileItem.user_id == user_id)).all()
    for item in old:
        db.add(ProfileItemRevision(user_id=user_id, item_id=item.id, text_en=item.text_en, text_es=item.text_es, reason="rebuilt"))
    db.execute(delete(ProfileItem).where(ProfileItem.user_id == user_id))
    db.flush()

    items: list[ProfileItem] = []
    current_job: ProfileItem | None = None
    current_sub: ProfileItem | None = None
    current_section = None
    for pos, (pe, ps) in enumerate(align(_content(en_master), _content(es_master))):
        ref = pe or ps
        assert ref is not None
        if ref.section != current_section:
            current_section, current_job, current_sub = ref.section, None, None
        role = ref.role
        parent = None
        if role == "job_header":
            current_sub = None
        elif role == "subheading":
            parent = current_job
        elif role in ("bullet", "labeled_bullet", "text"):
            parent = current_sub or current_job
        item = ProfileItem(
            user_id=user_id,
            section=ref.section,
            role=role,
            position=pos,
            parent_id=parent.id if parent else None,
            text_en=pe.text if pe else None,
            text_es=ps.text if ps else None,
            fields_en=parse_fields(pe.role, pe.text) if pe else None,
            fields_es=parse_fields(ps.role, ps.text) if ps else None,
            source_para_en=pe.index if pe else None,
            source_para_es=ps.index if ps else None,
            source_master_en=en_master.id if pe and en_master else None,
            source_master_es=es_master.id if ps and es_master else None,
        )
        db.add(item)
        db.flush()  # need the id for children
        db.add(ProfileItemRevision(user_id=user_id, item_id=item.id, text_en=item.text_en, text_es=item.text_es, reason="created"))
        if role == "job_header":
            current_job = item
        elif role == "subheading":
            current_sub = item
        items.append(item)
    db.commit()
    return items


def update_item(db: Session, item: ProfileItem, text_en: str | None, text_es: str | None) -> ProfileItem:
    if text_en is not None:
        item.text_en = text_en
        item.fields_en = parse_fields(item.role, text_en)
    if text_es is not None:
        item.text_es = text_es
        item.fields_es = parse_fields(item.role, text_es)
    db.add(ProfileItemRevision(user_id=item.user_id, item_id=item.id, text_en=item.text_en, text_es=item.text_es, reason="edited"))
    db.commit()
    return item


def structured(items: list[ProfileItem]) -> dict:
    """A readable nested view of the profile (used by the screens and, later, by the AI)."""
    by_parent: dict[int | None, list[ProfileItem]] = {}
    for it in sorted(items, key=lambda i: i.position):
        by_parent.setdefault(it.parent_id, []).append(it)

    def node(it: ProfileItem) -> dict:
        return {
            "id": it.id,
            "section": it.section,
            "role": it.role,
            "text_en": it.text_en,
            "text_es": it.text_es,
            "fields_en": it.fields_en,
            "fields_es": it.fields_es,
            "paired": it.text_en is not None and it.text_es is not None,
            "children": [node(c) for c in by_parent.get(it.id, [])],
        }

    sections: dict[str, list[dict]] = {}
    for it in by_parent.get(None, []):
        sections.setdefault(it.section, []).append(node(it))
    return sections
