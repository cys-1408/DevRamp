import { User, CreateUserInput } from "../models/user";
import { v4 as uuidv4 } from "uuid";

const users: Map<string, User> = new Map();

export class UserRepository {
  async findAll(): Promise<User[]> {
    return Array.from(users.values());
  }

  async create(input: CreateUserInput): Promise<User> {
    const user: User = { id: uuidv4(), ...input, createdAt: new Date().toISOString() };
    users.set(user.id, user);
    return user;
  }
}
