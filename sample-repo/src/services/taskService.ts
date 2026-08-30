import { Task, CreateTaskInput, UpdateTaskInput } from "../models/task";
import { TaskRepository } from "../repositories/taskRepository";

export class TaskService {
  private repo = new TaskRepository();

  async getAllTasks(): Promise<Task[]> {
    return this.repo.findAll();
  }

  async getTaskById(id: string): Promise<Task | undefined> {
    return this.repo.findById(id);
  }

  async createTask(input: CreateTaskInput): Promise<Task> {
    return this.repo.create(input);
  }

  async updateTask(id: string, input: UpdateTaskInput): Promise<Task | undefined> {
    return this.repo.update(id, input);
  }

  async deleteTask(id: string): Promise<void> {
    return this.repo.delete(id);
  }
}
