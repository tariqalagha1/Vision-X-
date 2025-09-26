#!/usr/bin/env python3
"""
Final test script to verify the chat interface is working correctly
"""

import requests
import json

def test_final_chat():
    """Test the chat API with various message types to ensure it's working properly"""
    
    url = "http://127.0.0.1:8888/api/chat"
    
    test_messages = [
        "Hello, how are you?",
        "Can you help me with security testing?",
        "What is SQL injection?",
        "Tell me about web application security",
        "How do I perform a vulnerability scan?"
    ]
    
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    
    print("🧪 Testing Chat Interface - Final Verification")
    print("=" * 50)
    
    success_count = 0
    total_tests = len(test_messages)
    
    for i, message in enumerate(test_messages, 1):
        print(f"\n📝 Test {i}/{total_tests}: '{message[:30]}{'...' if len(message) > 30 else ''}'")
        
        payload = {
            "message": message,
            "conversation_id": "test_session",
            "user_id": "test_user"
        }
        
        try:
            response = requests.post(url, json=payload, headers=headers, timeout=10)
            
            if response.status_code == 200:
                print(f"✅ SUCCESS: Status {response.status_code}")
                try:
                    response_data = response.json()
                    if 'response' in response_data:
                        print(f"📤 Response: {response_data['response'][:100]}{'...' if len(response_data['response']) > 100 else ''}")
                        success_count += 1
                    else:
                        print(f"⚠️  WARNING: No 'response' field in data: {response_data}")
                except:
                    print(f"⚠️  WARNING: Could not parse JSON response: {response.text[:100]}")
            else:
                print(f"❌ ERROR: Status {response.status_code}")
                try:
                    error_data = response.json()
                    print(f"📤 Error: {error_data}")
                except:
                    print(f"📤 Error Text: {response.text}")
                    
        except requests.exceptions.RequestException as e:
            print(f"❌ REQUEST ERROR: {e}")
    
    print("\n" + "=" * 50)
    print(f"🎯 FINAL RESULTS:")
    print(f"   ✅ Successful tests: {success_count}/{total_tests}")
    print(f"   📊 Success rate: {(success_count/total_tests)*100:.1f}%")
    
    if success_count == total_tests:
        print("🎉 ALL TESTS PASSED! Chat interface is working correctly.")
        return True
    else:
        print("⚠️  Some tests failed. Please check the issues above.")
        return False

if __name__ == "__main__":
    test_final_chat()