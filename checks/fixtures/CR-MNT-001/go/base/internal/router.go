package internal

func route(kind string) int {
	if kind == "tab" {
		return 1
	}
	return 0
}
