# TaskFlow API Reference

## Tasks

### GET /tasks
Returns a list of all tasks.

**Response:** `200 OK`
```json
[
  {
    "id": "uuid",
    "title": "Fix login bug",
    "description": "Users can't log in with special characters",
    "completed": false,
    "userId": "uuid",
    "createdAt": "2024-01-01T00:00:00.000Z",
    "updatedAt": "2024-01-01T00:00:00.000Z"
  }
]
```

### POST /tasks
Create a new task.

**Request body:**
```json
{
  "title": "string",
  "description": "string",
  "completed": false,
  "userId": "uuid"
}
```

### DELETE /tasks/:id
Delete a task by ID. Returns `204 No Content`.
