# TaskFlow API

A sample REST API project used for DevRamp demo purposes.

## Overview

TaskFlow is a simple task management REST API built with Node.js and Express.
It demonstrates a clean Controller → Service → Repository architecture.

## Tech Stack

- **Runtime:** Node.js 20
- **Framework:** Express 4
- **Language:** TypeScript
- **Database:** SQLite (via better-sqlite3)
- **Testing:** Jest + Supertest

## Project Structure

```
sample-repo/
├── src/
│   ├── index.ts              # Application entry point
│   ├── app.ts                # Express app factory
│   ├── controllers/
│   │   ├── taskController.ts
│   │   └── userController.ts
│   ├── services/
│   │   ├── taskService.ts
│   │   └── userService.ts
│   ├── repositories/
│   │   ├── taskRepository.ts
│   │   └── userRepository.ts
│   ├── models/
│   │   ├── task.ts
│   │   └── user.ts
│   ├── middleware/
│   │   ├── errorHandler.ts
│   │   └── requestLogger.ts
│   └── utils/
│       └── database.ts
├── tests/
│   ├── task.test.ts
│   └── user.test.ts
├── docs/
│   └── api-reference.md
├── package.json
├── tsconfig.json
└── README.md
```

## Getting Started

```bash
npm install
npm run build
npm start
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET    | /tasks | List all tasks |
| POST   | /tasks | Create a task |
| GET    | /tasks/:id | Get a task |
| PUT    | /tasks/:id | Update a task |
| DELETE | /tasks/:id | Delete a task |
| GET    | /users | List all users |
| POST   | /users | Create a user |

## Running Tests

```bash
npm test
```

## Contributing

See CONTRIBUTING.md for contribution guidelines.
