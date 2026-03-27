import requests
import sys
import json
from datetime import datetime
import time

class BIGTMusicAPITester:
    def __init__(self, base_url="https://soundcloud-seo-tool.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.session_token = None
        self.user_id = None
        self.tests_run = 0
        self.tests_passed = 0
        self.failed_tests = []

    def run_test(self, name, method, endpoint, expected_status, data=None, headers=None):
        """Run a single API test"""
        url = f"{self.api_url}/{endpoint}"
        test_headers = {'Content-Type': 'application/json'}
        
        if headers:
            test_headers.update(headers)
        
        if self.session_token:
            test_headers['Authorization'] = f'Bearer {self.session_token}'

        self.tests_run += 1
        print(f"\n🔍 Testing {name}...")
        print(f"   URL: {url}")
        print(f"   Method: {method}")
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=test_headers, timeout=30)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=test_headers, timeout=30)
            elif method == 'DELETE':
                response = requests.delete(url, headers=test_headers, timeout=30)

            success = response.status_code == expected_status
            
            print(f"   Status: {response.status_code} (Expected: {expected_status})")
            
            if success:
                self.tests_passed += 1
                print(f"✅ PASSED - {name}")
                try:
                    response_data = response.json() if response.text else {}
                    if response_data:
                        print(f"   Response: {json.dumps(response_data, indent=2)[:200]}...")
                except:
                    response_data = {}
                return True, response_data
            else:
                print(f"❌ FAILED - {name}")
                print(f"   Response: {response.text[:300]}")
                self.failed_tests.append({
                    'name': name,
                    'expected': expected_status,
                    'actual': response.status_code,
                    'response': response.text[:300]
                })
                return False, {}

        except Exception as e:
            print(f"❌ FAILED - {name} - Error: {str(e)}")
            self.failed_tests.append({
                'name': name,
                'error': str(e)
            })
            return False, {}

    def test_health_check(self):
        """Test health endpoint"""
        return self.run_test(
            "Health Check",
            "GET",
            "health",
            200
        )

    def test_global_analytics(self):
        """Test global analytics (public endpoint)"""
        return self.run_test(
            "Global Analytics",
            "GET",
            "analytics/global",
            200
        )

    def test_track_analyze(self):
        """Test track analysis endpoint with file upload"""
        print("🎵 Testing track analysis with file upload...")
        
        # Create a minimal test audio file (we'll simulate this)
        # In a real scenario, we'd upload an actual audio file
        # For testing, we'll test the endpoint structure and error handling
        
        # Test with no file (should fail)
        try:
            url = f"{self.api_url}/track/analyze"
            response = requests.post(url, timeout=30)
            
            if response.status_code == 422:  # FastAPI validation error for missing file
                print("✅ Track analyze endpoint correctly rejects requests without file")
                self.tests_run += 1
                self.tests_passed += 1
                return True
            else:
                print(f"❌ Expected 422 for missing file, got {response.status_code}")
                self.tests_run += 1
                self.failed_tests.append({
                    'name': 'Track Analyze - No File',
                    'expected': 422,
                    'actual': response.status_code,
                    'response': response.text[:300]
                })
                return False
                
        except Exception as e:
            print(f"❌ Track analyze test failed: {e}")
            self.tests_run += 1
            self.failed_tests.append({
                'name': 'Track Analyze - No File',
                'error': str(e)
            })
            return False

    def test_seo_generation(self):
        """Test SEO generation with Claude AI"""
        test_data = {
            "track_title": "Dark Aggressive Trap Beat",
            "genre": "dark_trap"
        }
        
        print("⏳ SEO Generation may take 10-15 seconds due to AI processing...")
        success, response = self.run_test(
            "SEO Generation (Basic)",
            "POST",
            "seo/generate",
            200,
            data=test_data
        )
        
        if success and response:
            # Validate response structure
            required_fields = ['title', 'description', 'tags']
            for field in required_fields:
                if field not in response:
                    print(f"❌ Missing field in SEO response: {field}")
                    return False
            
            if not isinstance(response.get('tags'), list):
                print(f"❌ Tags should be a list, got: {type(response.get('tags'))}")
                return False
                
            print(f"✅ SEO Generation response structure valid")
            print(f"   Generated title: {response.get('title', '')[:50]}...")
            print(f"   Tags count: {len(response.get('tags', []))}")
        
        # Test SEO generation with BPM and Key parameters (new feature)
        enhanced_test_data = {
            "track_title": "Midnight Phonk Drive",
            "genre": "phonk",
            "bpm": 140,
            "key": "F Minor",
            "artist": "Big T"
        }
        
        print("⏳ Testing enhanced SEO generation with BPM/Key...")
        success2, response2 = self.run_test(
            "SEO Generation (Enhanced with BPM/Key)",
            "POST",
            "seo/generate",
            200,
            data=enhanced_test_data
        )
        
        if success2 and response2:
            # Check if BPM and Key are mentioned in the generated content
            title = response2.get('title', '').lower()
            description = response2.get('description', '').lower()
            tags = ' '.join(response2.get('tags', [])).lower()
            
            bpm_mentioned = '140' in title or '140' in description or '140bpm' in tags
            key_mentioned = 'f minor' in title or 'f minor' in description or 'minor' in tags
            
            if bpm_mentioned or key_mentioned:
                print(f"✅ Enhanced SEO includes BPM/Key information")
            else:
                print(f"⚠️  BPM/Key not clearly mentioned in generated content")
        
        return success and success2

    def test_trending_tags(self):
        """Test trending tags scraper"""
        test_data = {
            "genre": "phonk",
            "sources": ["soundcloud", "youtube"]
        }
        
        success, response = self.run_test(
            "Trending Tags",
            "POST",
            "tags/trending",
            200,
            data=test_data
        )
        
        if success and response:
            # Validate response structure
            expected_keys = ['soundcloud', 'youtube', 'combined']
            for key in expected_keys:
                if key not in response:
                    print(f"❌ Missing key in trending tags response: {key}")
                    return False
                if not isinstance(response[key], list):
                    print(f"❌ {key} should be a list, got: {type(response[key])}")
                    return False
            
            print(f"✅ Trending tags response structure valid")
            print(f"   SoundCloud tags: {len(response.get('soundcloud', []))}")
            print(f"   YouTube tags: {len(response.get('youtube', []))}")
            print(f"   Combined tags: {len(response.get('combined', []))}")
        
        return success

    def create_test_session(self):
        """Create test user and session using MongoDB directly"""
        print("\n🔧 Creating test user and session...")
        
        # Generate test data
        timestamp = int(time.time())
        self.user_id = f"test-user-{timestamp}"
        self.session_token = f"test_session_{timestamp}"
        test_email = f"test.user.{timestamp}@example.com"
        
        # MongoDB commands to create test user and session
        mongo_commands = f"""
mongosh --eval "
use('test_database');
db.users.insertOne({{
  user_id: '{self.user_id}',
  email: '{test_email}',
  name: 'Test User {timestamp}',
  picture: 'https://via.placeholder.com/150',
  created_at: new Date()
}});
db.user_sessions.insertOne({{
  user_id: '{self.user_id}',
  session_token: '{self.session_token}',
  expires_at: new Date(Date.now() + 7*24*60*60*1000),
  created_at: new Date()
}});
print('Test user and session created successfully');
"
        """
        
        import subprocess
        try:
            result = subprocess.run(mongo_commands, shell=True, capture_output=True, text=True, timeout=30)
            if result.returncode == 0:
                print(f"✅ Test user created: {self.user_id}")
                print(f"✅ Test session created: {self.session_token}")
                return True
            else:
                print(f"❌ Failed to create test user: {result.stderr}")
                return False
        except Exception as e:
            print(f"❌ Error creating test user: {e}")
            return False

    def test_auth_me(self):
        """Test auth/me endpoint with session token"""
        if not self.session_token:
            print("❌ No session token available for auth test")
            return False
            
        return self.run_test(
            "Auth Me",
            "GET",
            "auth/me",
            200
        )

    def test_presets_crud(self):
        """Test presets CRUD operations"""
        if not self.session_token:
            print("❌ No session token available for presets test")
            return False
        
        # Test GET presets (should be empty initially)
        success, _ = self.run_test(
            "Get Presets (Empty)",
            "GET",
            "presets",
            200
        )
        
        if not success:
            return False
        
        # Test CREATE preset
        preset_data = {
            "name": "Test Dark Trap Preset",
            "track_title": "Aggressive Dark Beat",
            "genre": "dark_trap",
            "generated_title": "🔥 AGGRESSIVE DARK BEAT (Official Audio) | BIG T MUSIC @BigTDarkBeats",
            "generated_description": "Dark trap beat with heavy 808s and aggressive vibes. Follow @BigTDarkBeats for more!",
            "generated_tags": ["#DarkTrap", "#BigTMusic", "#TrapBeats", "#808Bass"]
        }
        
        success, response = self.run_test(
            "Create Preset",
            "POST",
            "presets",
            200,
            data=preset_data
        )
        
        if not success:
            return False
        
        preset_id = response.get('preset_id')
        if not preset_id:
            print("❌ No preset_id in create response")
            return False
        
        # Test GET presets (should have 1 preset now)
        success, response = self.run_test(
            "Get Presets (With Data)",
            "GET",
            "presets",
            200
        )
        
        if success and response:
            if not isinstance(response, list) or len(response) == 0:
                print("❌ Expected non-empty list of presets")
                return False
            print(f"✅ Found {len(response)} preset(s)")
        
        # Test DELETE preset
        success, _ = self.run_test(
            "Delete Preset",
            "DELETE",
            f"presets/{preset_id}",
            200
        )
        
        return success

    def test_analytics_stats(self):
        """Test analytics stats (protected endpoint)"""
        if not self.session_token:
            print("❌ No session token available for analytics test")
            return False
            
        success, response = self.run_test(
            "Analytics Stats",
            "GET",
            "analytics/stats",
            200
        )
        
        if success and response:
            expected_keys = ['total_generations', 'total_presets', 'total_tag_scrapes', 'recent_activity']
            for key in expected_keys:
                if key not in response:
                    print(f"❌ Missing key in analytics response: {key}")
                    return False
            
            print(f"✅ Analytics stats structure valid")
            print(f"   Total generations: {response.get('total_generations', 0)}")
            print(f"   Total presets: {response.get('total_presets', 0)}")
            print(f"   Recent activity items: {len(response.get('recent_activity', []))}")
        
        return success

    def cleanup_test_data(self):
        """Clean up test data from MongoDB"""
        if not self.user_id:
            return
            
        print(f"\n🧹 Cleaning up test data...")
        
        mongo_commands = f"""
mongosh --eval "
use('test_database');
db.users.deleteMany({{user_id: '{self.user_id}'}});
db.user_sessions.deleteMany({{user_id: '{self.user_id}'}});
db.seo_presets.deleteMany({{user_id: '{self.user_id}'}});
db.analytics_events.deleteMany({{user_id: '{self.user_id}'}});
print('Test data cleaned up');
"
        """
        
        import subprocess
        try:
            subprocess.run(mongo_commands, shell=True, capture_output=True, text=True, timeout=30)
            print(f"✅ Test data cleaned up for user: {self.user_id}")
        except Exception as e:
            print(f"⚠️  Error cleaning up test data: {e}")

    def run_all_tests(self):
        """Run all API tests"""
        print("🚀 Starting BIG T MUSIC SEO Dashboard API Tests")
        print(f"🌐 Base URL: {self.base_url}")
        print("=" * 60)
        
        # Test public endpoints first
        print("\n📋 TESTING PUBLIC ENDPOINTS")
        print("-" * 30)
        
        self.test_health_check()
        self.test_global_analytics()
        
        # Test AI endpoints (may be slow)
        print("\n🤖 TESTING AI ENDPOINTS")
        print("-" * 30)
        
        self.test_seo_generation()
        self.test_trending_tags()
        
        # Test new audio analysis endpoint
        print("\n🎵 TESTING AUDIO ANALYSIS ENDPOINTS")
        print("-" * 30)
        
        self.test_track_analyze()
        
        # Create test session for protected endpoints
        print("\n🔐 TESTING PROTECTED ENDPOINTS")
        print("-" * 30)
        
        if self.create_test_session():
            self.test_auth_me()
            self.test_presets_crud()
            self.test_analytics_stats()
        else:
            print("❌ Skipping protected endpoint tests - failed to create test session")
        
        # Print summary
        print("\n" + "=" * 60)
        print("📊 TEST SUMMARY")
        print("=" * 60)
        print(f"Tests run: {self.tests_run}")
        print(f"Tests passed: {self.tests_passed}")
        print(f"Tests failed: {len(self.failed_tests)}")
        print(f"Success rate: {(self.tests_passed/self.tests_run*100):.1f}%" if self.tests_run > 0 else "0%")
        
        if self.failed_tests:
            print("\n❌ FAILED TESTS:")
            for test in self.failed_tests:
                print(f"  - {test['name']}")
                if 'error' in test:
                    print(f"    Error: {test['error']}")
                else:
                    print(f"    Expected: {test['expected']}, Got: {test['actual']}")
        
        # Cleanup
        self.cleanup_test_data()
        
        return self.tests_passed == self.tests_run

def main():
    tester = BIGTMusicAPITester()
    success = tester.run_all_tests()
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())