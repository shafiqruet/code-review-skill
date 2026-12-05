use sqlx::PgPool;

pub struct Report {
    pub rows: Vec<String>,
}

pub async fn build_report(pool: &PgPool, ids: &[i64]) -> Result<Vec<String>, sqlx::Error> {
    let mut rows = Vec::new();
    for id in ids {
        let title: String = sqlx::query_scalar("SELECT title FROM tabs WHERE id = $1")
            .bind(id)
            .fetch_one(pool)
            .await?;
        rows.push(title);
    }
    Ok(rows)
}
