import { Router, Request, Response } from "express";
import { TaskService } from "../services/taskService";

export const taskRouter = Router();
const taskService = new TaskService();

taskRouter.get("/", async (_req: Request, res: Response) => {
  const tasks = await taskService.getAllTasks();
  res.json(tasks);
});

taskRouter.get("/:id", async (req: Request, res: Response) => {
  const task = await taskService.getTaskById(req.params.id);
  if (!task) {
    res.status(404).json({ error: "Task not found" });
    return;
  }
  res.json(task);
});

taskRouter.post("/", async (req: Request, res: Response) => {
  const task = await taskService.createTask(req.body);
  res.status(201).json(task);
});

taskRouter.put("/:id", async (req: Request, res: Response) => {
  const task = await taskService.updateTask(req.params.id, req.body);
  if (!task) {
    res.status(404).json({ error: "Task not found" });
    return;
  }
  res.json(task);
});

taskRouter.delete("/:id", async (req: Request, res: Response) => {
  await taskService.deleteTask(req.params.id);
  res.status(204).send();
});
