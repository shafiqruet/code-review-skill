use sqlx::PgPool;

pub struct Report {
    pub rows: Vec<String>,
}

pub async fn build_report(pool: &PgPool, ids: &[i64]) -> Result<Vec<String>, sqlx::Error> {
    let mut rows = Vec::new();
    for id in ids {
        rows.push(format!("tab {}", id));
    }
    Ok(rows)
}
