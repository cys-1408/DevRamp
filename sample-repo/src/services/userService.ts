import { User, CreateUserInput } from "../models/user";
import { UserRepository } from "../repositories/userRepository";

export class UserService {
  private repo = new UserRepository();

  async getAllUsers(): Promise<User[]> {
    return this.repo.findAll();
  }

  async createUser(input: CreateUserInput): Promise<User> {
    return this.repo.create(input);
  }
}
