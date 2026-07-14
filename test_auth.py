import unittest
import os
import sqlite3
import uuid
from auth import (
    register_user,
    authenticate_user,
    retrieve_user_threads,
    add_user_thread,
    hash_password,
    verify_password
)

class TestAuthSystem(unittest.TestCase):
    
    def setUp(self):
        # Generate unique test username
        self.test_username = f"test-user-{uuid.uuid4()}"
        self.test_password = "SecurePassword123!"
        self.conn = sqlite3.connect('chatbot.db')
        
    def tearDown(self):
        # Clean up database records created for the test user
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM users WHERE username = ?", (self.test_username,))
        cursor.execute("DELETE FROM user_threads WHERE username = ?", (self.test_username,))
        self.conn.commit()
        self.conn.close()
        
    def test_password_hashing(self):
        password = "my-secret-password"
        h = hash_password(password)
        self.assertNotEqual(password, h)
        self.assertTrue(verify_password(password, h))
        self.assertFalse(verify_password("wrong-password", h))
        
    def test_user_registration_and_auth(self):
        # Register a new user
        reg_success = register_user(self.test_username, self.test_password)
        self.assertTrue(reg_success)
        
        # Test duplicate registration fails
        reg_duplicate = register_user(self.test_username, "different_pass")
        self.assertFalse(reg_duplicate)
        
        # Authenticate with correct password
        auth_success = authenticate_user(self.test_username, self.test_password)
        self.assertTrue(auth_success)
        
        # Authenticate with incorrect password
        auth_fail_pw = authenticate_user(self.test_username, "wrong_pass")
        self.assertFalse(auth_fail_pw)
        
        # Authenticate with non-existent user
        auth_fail_user = authenticate_user("non-existent-user", "pass")
        self.assertFalse(auth_fail_user)
        
    def test_user_thread_mapping(self):
        # Initial threads list should be empty
        threads_empty = retrieve_user_threads(self.test_username)
        self.assertEqual(len(threads_empty), 0)
        
        # Add a thread ID
        tid_1 = str(uuid.uuid4())
        add_user_thread(self.test_username, tid_1)
        
        # Add a second thread ID
        tid_2 = str(uuid.uuid4())
        add_user_thread(self.test_username, tid_2)
        
        # Retrieve and verify
        threads = retrieve_user_threads(self.test_username)
        self.assertEqual(len(threads), 2)
        self.assertIn(tid_1, threads)
        self.assertIn(tid_2, threads)

if __name__ == '__main__':
    unittest.main()
