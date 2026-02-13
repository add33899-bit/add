const fs = require('fs');
const path = require('path');

const promptsDir = './src/InsertImage/prompts';
const outputDir = './public/挿入画像';

// Ensure output directory exists
if (!fs.existsSync(outputDir)) {
  fs.mkdirSync(outputDir, { recursive: true });
}

// Read all .md files
const files = fs.readdirSync(promptsDir)
  .filter(f => f.endsWith('.md'))
  .sort();

const jobs = [];

files.forEach(filename => {
  const filePath = path.join(promptsDir, filename);
  const content = fs.readFileSync(filePath, 'utf-8');
  
  // Extract prompt from triple backticks
  const promptMatch = content.match(/```\n([\s\S]+?)\n```/);
  if (!promptMatch) {
    console.error(`No prompt found in ${filename}`);
    return;
  }
  
  const prompt = promptMatch[1].trim();
  
  // Extract image name from markdown
  const imageNameMatch = content.match(/\*\*生成画像名\*\*:\s*`([^`]+)`/);
  if (!imageNameMatch) {
    console.error(`No image name found in ${filename}`);
    return;
  }
  
  const imageName = imageNameMatch[1];
  const nameWithoutExt = imageName.replace('.png', '');
  
  jobs.push({
    name: nameWithoutExt,
    prompt: prompt,
    output: `public/挿入画像/${imageName}`
  });
});

// Write jobs.json
fs.writeFileSync('remaining_jobs.json', JSON.stringify(jobs, null, 2));

console.log(`Created ${jobs.length} jobs in remaining_jobs.json`);
