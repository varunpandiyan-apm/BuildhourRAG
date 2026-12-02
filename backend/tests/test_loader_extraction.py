"""Offline extraction tests — no network required."""

from app.rag.loader import extract_sections


SAMPLE_HTML = """
<html><head><title>Sample</title></head>
<body>
  <div class="wrapper">
    <div class="content">
      <header><h1>HDFC Flexi Cap Direct Plan Growth</h1>
        <span>Equity</span><span>Very High Risk</span>
        <span>Expense ratio</span><span>0.74%</span>
        <span>Min. for SIP</span><span>₹100</span>
      </header>
      <section>
        <h2>Exit load, stamp duty and tax</h2>
        <p>Exit load of 1% if redeemed within 1 year</p>
        <table>
          <tr><th>Item</th><th>Value</th></tr>
          <tr><td>Stamp duty</td><td>0.005%</td></tr>
        </table>
      </section>
      <section>
        <h2>About HDFC Flexi Cap Direct Plan Growth</h2>
        <p>Fund benchmark NIFTY 500 Total Return Index</p>
      </section>
      <section>
        <h2>Compare similar funds</h2>
        <p>ITI Flexi Cap +17.95%</p>
      </section>
      <section>
        <h2>Let's have a closer look</h2>
        <h3>HDFC Gilt Fund Direct Growth</h3>
        <p>Debt scheme outside the allowlisted corpus. AUM ₹2,000Cr</p>
        <h3>HDFC Overnight Fund Direct Growth</h3>
        <p>Debt scheme outside the allowlisted corpus. AUM ₹1,000Cr</p>
      </section>
      <section>
        <h2>View Mutual Funds from Other AMCs</h2>
        <p>SBI Mutual Fund, Axis Mutual Fund</p>
      </section>
    </div>
    <div class="mega-menu">
      <h3>Fund Categories</h3><h4>Long</h4>
      <p>Stocks F&amp;O Mutual Funds Calculators Blog</p>
    </div>
  </div>
  <footer>© 2016-2026 Groww. All rights reserved.</footer>
</body></html>
"""


def test_extracts_title_and_sections():
    title, sections = extract_sections(SAMPLE_HTML)
    assert title == "HDFC Flexi Cap Direct Plan Growth"
    headings = [section["heading"] for section in sections]
    assert "Exit load, stamp duty and tax" in headings
    assert "About HDFC Flexi Cap Direct Plan Growth" in headings


def test_overview_contains_key_facts():
    _, sections = extract_sections(SAMPLE_HTML)
    overview = sections[0]
    assert overview["heading"] == "Overview"
    assert "0.74%" in overview["text"]
    assert "Very High Risk" in overview["text"]


def test_tables_become_pipe_rows():
    _, sections = extract_sections(SAMPLE_HTML)
    exit_section = next(
        section for section in sections if section["heading"].startswith("Exit load")
    )
    assert "Stamp duty | 0.005%" in exit_section["text"]


def test_denied_sections_are_dropped():
    _, sections = extract_sections(SAMPLE_HTML)
    assert all("compare similar funds" not in s["heading"].lower() for s in sections)


def test_denied_subtree_is_dropped():
    """Scheme cards nested under a denied heading must not leak in."""
    _, sections = extract_sections(SAMPLE_HTML)
    blob = " ".join(section["text"] for section in sections)
    headings = " ".join(section["heading"] for section in sections)
    assert "Gilt Fund" not in headings
    assert "Overnight Fund" not in headings
    assert "1,000Cr" not in blob
    assert "View Mutual Funds from Other AMCs" not in headings


def test_footer_menu_is_not_captured():
    _, sections = extract_sections(SAMPLE_HTML)
    headings = [section["heading"] for section in sections]
    assert "Fund Categories" not in headings
    assert "Long" not in headings


def test_footer_is_not_captured():
    _, sections = extract_sections(SAMPLE_HTML)
    blob = " ".join(section["text"] for section in sections)
    assert "© 2016-2026 Groww" not in blob
    assert "Stocks F&O Mutual Funds Calculators Blog" not in blob
