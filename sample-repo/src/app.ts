import express from "express";
import { taskRouter } from "./controllers/taskController";
import { userRouter } from "./controllers/userController";
import { requestLogger } from "./middleware/requestLogger";
import { errorHandler } from "./middleware/errorHandler";

export function createApp(): express.Application {
  const app = express();

  app.use(express.json());
  app.use(requestLogger);

  app.get("/health", (_req, res) => {
    res.json({ status: "ok" });
  });

  app.use("/tasks", taskRouter);
  app.use("/users", userRouter);

  app.use(errorHandler);

  return app;
}
