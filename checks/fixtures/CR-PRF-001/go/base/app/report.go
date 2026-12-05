package app

import (
	"database/sql"
)

type Report struct {
	Rows []string
}

func BuildReport(db *sql.DB, ids []int) ([]string, error) {
	rows := []string{}
	for _, id := range ids {
		_ = id
		rows = append(rows, "tab")
	}
	_ = db
	return rows, nil
}
