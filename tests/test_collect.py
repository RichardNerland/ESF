import pymupdf
import pytest

from esf.extraction import collect


def _fake_listing(pages, total):
    """get_json_cached stand-in: page n returns pages[n-1]; headers say len(pages) pages."""
    calls = []

    def fake(url, cache, params=None, refresh=False, keep_headers=()):
        calls.append(params["page"])
        body = pages[params["page"] - 1]
        return {"body": body, "headers": {"x-wp-total": str(total),
                                          "x-wp-totalpages": str(len(pages))}}, True
    return fake, calls


def _items(start, n):
    return [{"id": i, "date": "2024-01-01", "title": {"rendered": f"r{i}"},
             "source_url": f"https://x.org/r{i}.pdf"} for i in range(start, start + n)]


def test_list_walks_all_pages_even_after_short_page(monkeypatch, caplog):
    # Page 1 is short (hidden items) but there are 3 pages; stopping early would lose 50.
    fake, calls = _fake_listing([_items(0, 98), _items(100, 100), _items(200, 50)], total=250)
    monkeypatch.setattr(collect.http, "get_json_cached", fake)
    items = collect.list_wp_media("https://x.org", cache=None)
    assert calls == [1, 2, 3]
    assert len(items) == 248
    assert "X-WP-Total says 250" in caplog.text


def test_list_rejects_duplicate_ids(monkeypatch):
    fake, _ = _fake_listing([_items(0, 2), _items(1, 2)], total=4)
    monkeypatch.setattr(collect.http, "get_json_cached", fake)
    with pytest.raises(RuntimeError, match="duplicate media ids"):
        collect.list_wp_media("https://x.org", cache=None)


def test_is_report_and_doc_id():
    excl = ["candidate-pack", "(^|-)rfp"]
    assert collect.is_report("https://x.org/a/Forestry-Study.pdf", excl)
    assert not collect.is_report("https://x.org/a/Senior-Candidate-Pack.pdf", excl)
    assert not collect.is_report("https://x.org/a/2023-RFP-Feed.pdf", excl)
    assert collect.doc_id_for("GATSBY", "https://x.org/u/Rwanda_Tea (v2).pdf") == \
        "GATSBY-rwanda-tea-v2"


def _pdf(path, text):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), text)
    doc.save(path)
    return path


def test_inspect_pdf_statuses(tmp_path):
    report = _pdf(tmp_path / "r.pdf", "Timber value chain study: sawmill recovery is 35% in "
                                      "Tanzania plantations.")
    job = _pdf(tmp_path / "j.pdf", "Deputy Director. Candidate pack. How to apply: send a CV "
                                   "before the closing date for applications.")
    blank = _pdf(tmp_path / "b.pdf", "")
    broken = tmp_path / "x.pdf"
    broken.write_bytes(b"not a pdf")
    assert collect.inspect_pdf(report) == (1, "collected")
    assert collect.inspect_pdf(job) == (1, "excluded_admin")
    assert collect.inspect_pdf(blank) == (1, "no_text")
    assert collect.inspect_pdf(broken) == (None, "unreadable")
