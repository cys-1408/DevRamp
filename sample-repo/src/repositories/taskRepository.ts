import { Task, CreateTaskInput, UpdateTaskInput } from "../models/task";
import { v4 as uuidv4 } from "uuid";

// In-memory store for demo purposes
const tasks: Map<string, Task> = new Map();

export class TaskRepository {
  async findAll(): Promise<Task[]> {
    return Array.from(tasks.values());
  }

  async findById(id: string): Promise<Task | undefined> {
    return tasks.get(id);
  }

  async create(input: CreateTaskInput): Promise<Task> {
    const now = new Date().toISOString();
    const task: Task = { id: uuidv4(), ...input, createdAt: now, updatedAt: now };
    tasks.set(task.id, task);
    return task;
  }

  async update(id: string, input: UpdateTaskInput): Promise<Task | undefined> {
    const existing = tasks.get(id);
    if (!existing) return undefined;
    const updated = { ...existing, ...input, updatedAt: new Date().toISOString() };
    tasks.set(id, updated);
    return updated;
  }

  async delete(id: string): Promise<void> {
    tasks.delete(id);
  }
}
