package app

func BuildReport(ids []int) []string {
	rows := []string{}
	for i := 0; i < len(ids); i++ {
		rows = append(rows, "tab")
	}
	return rows
}
