def workspace_summary(request, workspace_id):
    tabs = Tab.objects.filter(workspace_id=workspace_id)
    rows = []
    for tab in tabs:
        rows.append({"title": tab.title, "bookmarks": tab.bookmarks.count()})
    return JsonResponse({"tabs": rows})
