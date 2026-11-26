// Base-revision context for the CR-COR-002 fixture.
//
// The diff removes `strip_tracking` from src/state.rs. This file is the
// caller that the golden finding names, so the fixture can prove the symbol
// is still referenced outside the diff.
pub fn render_tracking_footer(url: &str) -> String {
    let cleaned = strip_tracking(url);
    format!("<footer>{cleaned}</footer>")
}
