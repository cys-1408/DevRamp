import { Router, Request, Response } from "express";
import { UserService } from "../services/userService";

export const userRouter = Router();
const userService = new UserService();

userRouter.get("/", async (_req: Request, res: Response) => {
  const users = await userService.getAllUsers();
  res.json(users);
});

userRouter.post("/", async (req: Request, res: Response) => {
  const user = await userService.createUser(req.body);
  res.status(201).json(user);
});
