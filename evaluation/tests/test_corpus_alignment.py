"""Synthetic offline tests for Harf M9.6-D1 corpus alignment & audit guards.

Uses strictly author-created synthetic examples (zero private Rekhta excerpts).
Covers all 20 required edge cases for three-script alignment and dataset integrity.
"""

from __future__ import annotations

import json
from pathlib import Path

from evaluation.corpus_alignment import align_three_scripts, tokenize_target_script
from scripts.audit_rekhta_corpus import _infer_poet_slug, _propose_splits, _structural_audit


def test_01_valid_three_script_alignment() -> None:
    res = align_three_scripts(
        line_id="syn_01",
        urdu="دل کی بات",
        roman="dil kī bāt",
        devanagari="दिल की बात",
    )
    assert res.status == "structurally_aligned"
    assert res.cross_script_connector_match is True
    assert len(res.roman.pairs) == 3
    assert len(res.devanagari.pairs) == 3


def test_02_missing_script_fails_explicitly() -> None:
    res_no_rom = align_three_scripts(
        line_id="syn_02a",
        urdu="دل کی بات",
        roman="",
        devanagari="दिल की बात",
    )
    assert res_no_rom.status == "failed_alignment"
    assert "missing_target_script" in res_no_rom.roman.failure_reasons

    res_no_urdu = align_three_scripts(
        line_id="syn_02b",
        urdu="",
        roman="dil",
        devanagari="दिल",
    )
    assert res_no_urdu.status == "failed_alignment"
    assert "missing_source_urdu" in res_no_urdu.roman.failure_reasons


def test_03_duplicate_record_detection() -> None:
    row = {
        "line_id": "p1_l1",
        "couplet_id": "p1_c1",
        "poem_id": "p1",
        "poet_slug": "poet-a",
        "source_pair": 1,
        "source_line": 1,
        "source_url": "https://www.rekhta.org/ghazals/example-poet-a-ghazals",
        "urdu": "دل کی بات",
        "roman": "dil kī bāt",
        "devanagari": "दिल की बात",
        "flags": "",
        "review_status": "pending",
        "api_permitted": False,
        "split": "unassigned",
    }
    row_dup = {**row, "line_id": "p2_l1", "couplet_id": "p2_c1", "poem_id": "p2"}
    poems = [
        {
            "poem_id": "p1",
            "raw_poet_slug": "poet-a",
            "poet_slug": "poet-a",
            "couplets_count": 1,
            "rows": [row],
        },
        {
            "poem_id": "p2",
            "raw_poet_slug": "poet-a",
            "poet_slug": "poet-a",
            "couplets_count": 1,
            "rows": [row_dup],
        },
    ]
    summary = _structural_audit(poems, [row, row_dup], [])
    assert summary["duplicate_urdu_lines"] == 1
    assert summary["duplicate_complete_couplets"] == 1
    assert summary["exact_duplicate_poems"] == 1


def test_04_repeated_urdu_token() -> None:
    res = align_three_scripts(
        line_id="syn_04",
        urdu="دل دل دل",
        roman="dil dil dil",
        devanagari="दिल दिल दिल",
    )
    assert res.status == "structurally_aligned"
    assert [p.src_indices for p in res.roman.pairs] == [(0,), (1,), (2,)]
    assert [p.tgt_indices for p in res.roman.pairs] == [(0,), (1,), (2,)]


def test_05_different_token_segmentation_1to2_and_2to1() -> None:
    # 1 Urdu token mapped to 2 target atoms
    res_split = align_three_scripts(
        line_id="syn_05a",
        urdu="خوشبو",
        roman="ḳhush bū",
        devanagari="ख़ुश बू",
    )
    assert any(p.transition == "1:2" for p in res_split.roman.pairs)

    # 2 Urdu tokens merged into 1 target atom
    res_merge = align_three_scripts(
        line_id="syn_05b",
        urdu="خوش بو",
        roman="ḳhushbū",
        devanagari="ख़ुशबू",
    )
    assert any(p.transition == "2:1" for p in res_merge.roman.pairs)


def test_06_chained_izafat() -> None:
    res = align_three_scripts(
        line_id="syn_06",
        urdu="آہنگ شوق یار",
        roman="āhang-e-shauq-e-yār",
        devanagari="आहंग-ए-शौक़-ए-यार",
    )
    assert res.status == "structurally_aligned"
    assert res.cross_script_connector_match is True
    assert res.roman.connectors_owned == {0: "IZAFAT", 1: "IZAFAT"}
    assert res.devanagari.connectors_owned == {0: "IZAFAT", 1: "IZAFAT"}


def test_07_atf_with_independent_written_conjunction() -> None:
    res = align_three_scripts(
        line_id="syn_07",
        urdu="شب و روز",
        roman="shab-o-roz",
        devanagari="शब-ओ-रोज़",
    )
    assert res.status == "structurally_aligned"
    assert res.cross_script_connector_match is True
    assert res.roman.pairs[0].transition == "atf_fold"
    assert res.roman.pairs[0].src_indices == (0, 1, 2)
    assert res.roman.connectors_owned == {0: "ATF"}
    assert res.devanagari.connectors_owned == {0: "ATF"}


def test_08_compound_hyphen_ambiguity() -> None:
    res = align_three_scripts(
        line_id="syn_08",
        urdu="خوں شدن",
        roman="ḳhūñ-shudan",
        devanagari="ख़ूँ-शुदन",
    )
    assert res.status == "structurally_aligned"
    assert res.roman.connectors_owned == {0: "COMPOUND"}
    assert res.devanagari.connectors_owned == {0: "COMPOUND"}


def test_09_persian_plural_plus_izafat() -> None:
    res = align_three_scripts(
        line_id="syn_09",
        urdu="نغمہ ہائے دل",
        roman="naġhma-hā-e-dil",
        devanagari="नग़्मा-हा-ए-दिल",
    )
    assert res.cross_script_connector_match is True
    assert res.roman.connectors_owned.get(1) == "IZAFAT"
    assert res.devanagari.connectors_owned.get(1) == "IZAFAT"


def test_10_punctuation_preservation() -> None:
    atoms_r = tokenize_target_script("dil, kyā?", script="roman")
    assert [a.text for a in atoms_r] == ["dil", ",", "kyā", "?"]
    assert [a.is_punct for a in atoms_r] == [False, True, False, True]

    res = align_three_scripts(
        line_id="syn_10",
        urdu="دل، کیا؟",
        roman="dil, kyā?",
        devanagari="दिल, क्या?",
    )
    assert res.status in {"structurally_aligned", "manual_review_required"}
    assert any(p.tgt_surfaces == (",",) for p in res.roman.pairs)


def test_11_apostrophes_preserved() -> None:
    atoms = tokenize_target_script("'ġhālib' 'ishq", script="roman")
    assert atoms[0].text == "'ġhālib'"
    assert atoms[1].text == "'ishq"


def test_12_unicode_combining_marks() -> None:
    # Decomposed Devanagari nukta (U+0916 + U+093C) & Urdu zero-width-friendly NFC handling
    res = align_three_scripts(
        line_id="syn_12",
        urdu="خواب",
        roman="ḳhvāb",
        devanagari="ख\u093c्वाब",
    )
    assert res.status == "structurally_aligned"
    assert res.devanagari.pairs[0].tgt_surfaces[0].startswith("ख़")


def test_13_non_bmp_characters_do_not_crash() -> None:
    res = align_three_scripts(
        line_id="syn_13",
        urdu="دل 𐐷",
        roman="dil 𐐷",
        devanagari="दिल 𐐷",
    )
    assert res.status in {"structurally_aligned", "manual_review_required", "partial_alignment"}
    assert len(res.urdu_tokens) >= 2


def test_14_missing_lexical_candidate_uses_skeleton_only() -> None:
    res = align_three_scripts(
        line_id="syn_14",
        urdu="پرتو",
        roman="partau",
        devanagari="परतौ",
        roman_lex_lookup={},
        deva_lex_lookup={},
    )
    assert res.status == "structurally_aligned"
    assert "lexicon_exact" not in res.roman.pairs[0].evidence


def test_15_ambiguous_alignment_tie_detected() -> None:
    # Two identical target atoms vs one source token creates equal-cost skip choices
    res = align_three_scripts(
        line_id="syn_15",
        urdu="دل",
        roman="dil dil",
        devanagari="दिल दिल",
    )
    assert res.status in {"ambiguous_alignment", "partial_alignment"}
    assert res.roman.unaligned_tgt_indices or res.roman.ambiguous_steps > 0


def test_16_cross_script_connector_disagreement_flagged() -> None:
    res = align_three_scripts(
        line_id="syn_16",
        urdu="جنبش لب",
        roman="jumbish-e-lab",
        devanagari="जुम्बिश लब",
    )
    assert res.cross_script_connector_match is False
    assert res.status == "manual_review_required"
    assert any("cross_script_connector_disagreement" in r for r in res.reasons)


def test_17_roman_notation_variation_compatible() -> None:
    res = align_three_scripts(
        line_id="syn_17",
        urdu="خوش شام",
        roman="xush śām",
        devanagari="ख़ुश शाम",
    )
    # Must align structurally without falsely mutating raw target surface.
    assert res.roman.pairs[0].tgt_surfaces == ("xush",)
    assert res.roman.pairs[1].tgt_surfaces == ("śām",)


def test_18_failed_alignment_abstains() -> None:
    res = align_three_scripts(
        line_id="syn_18",
        urdu="دل جان شب غم",
        roman="x",
        devanagari="दिल जान शब ग़म",
    )
    assert res.status == "failed_alignment"
    assert "excessive_unaligned_source" in res.roman.failure_reasons


def test_19_permission_status_preserved_and_blank_poet_inferred_audit_only() -> None:
    assert _infer_poet_slug("", "abc-shakeb-jalali-ghazals") == "shakeb-jalali"
    row = {
        "line_id": "s1_l1",
        "couplet_id": "s1_c1",
        "poem_id": "abc-shakeb-jalali-ghazals",
        "poet_slug": "",
        "source_pair": 1,
        "source_line": 1,
        "source_url": "https://www.rekhta.org/ghazals/abc-shakeb-jalali-ghazals",
        "urdu": "دل",
        "roman": "dil",
        "devanagari": "दिल",
        "flags": "",
        "review_status": "pending",
        "api_permitted": False,
        "split": "unassigned",
    }
    poems = [
        {
            "poem_id": "abc-shakeb-jalali-ghazals",
            "raw_poet_slug": "",
            "poet_slug": "shakeb-jalali",
            "couplets_count": 1,
            "rows": [row],
        }
    ]
    summary = _structural_audit(poems, [row], [])
    assert summary["blank_poet_slug_poems"] == 1
    assert summary["poet_distribution_ghazals"] == {"shakeb-jalali": 1}
    assert summary["review_status_counts"] == {"pending": 1}
    assert summary["api_permitted_counts"] == {"False": 1}
    assert summary["split_counts"] == {"unassigned": 1}


def test_20_poem_level_duplicate_grouping_in_proposed_splits(
    tmp_path: Path, monkeypatch: object
) -> None:
    import scripts.audit_rekhta_corpus as mod

    monkeypatch.setattr(mod, "OUT_DIR", tmp_path)  # type: ignore[attr-defined]
    base_row = {"urdu": "دل کی بات"}
    poems = [
        {"poem_id": f"irfan-{i}", "poet_slug": "irfan-siddiqi", "rows": [{"urdu": f"شعر {i}"}]}
        for i in range(10)
    ]
    # Add exact duplicate of irfan-0
    poems.append(
        {"poem_id": "irfan-0-dup", "poet_slug": "irfan-siddiqi", "rows": [{"urdu": "شعر 0"}]}
    )
    # Add Shakeb & Ahmad Mushtaq
    poems.append({"poem_id": "shakeb-1", "poet_slug": "shakeb-jalali", "rows": [base_row]})
    poems.append({"poem_id": "ahmad-1", "poet_slug": "ahmad-mushtaq", "rows": [{"urdu": "آسماں"}]})

    res = _propose_splits(poems, [])
    plan = json.loads((tmp_path / "proposed_splits.json").read_text(encoding="utf-8"))
    splits = plan["stratified_poem_level_70_15_15"]
    # Exact duplicate pair MUST reside in the exact same split.
    owner_0 = [k for k in ("example_bank", "dev", "held_out_eval") if "irfan-0" in splits[k]]
    owner_dup = [k for k in ("example_bank", "dev", "held_out_eval") if "irfan-0-dup" in splits[k]]
    assert owner_0 == owner_dup
    assert "ahmad-1" in splits["dev"]
    assert "shakeb-1" in splits["held_out_eval"]
    assert res["duplicate_clusters_merged"] == 1
